# Entity-Relationship Diagram

```mermaid
erDiagram
    CUSTOMERS ||--o{ ACCOUNTS : owns
    ACCOUNTS ||--o{ TRANSFERS : "sends (from_account_id)"
    ACCOUNTS ||--o{ TRANSFERS : "receives (to_account_id)"
    TRANSFERS ||--|{ LEDGER_ENTRIES : "records (1 debit + 1 credit)"
    ACCOUNTS ||--o{ LEDGER_ENTRIES : "is affected by"

    CUSTOMERS {
        UUID id PK
        STRING full_name
        STRING email UK
        TIMESTAMPTZ created_at
    }
    ACCOUNTS {
        UUID id PK
        UUID customer_id FK
        STRING currency
        DECIMAL balance "CHECK >= 0"
        TIMESTAMPTZ created_at
    }
    TRANSFERS {
        UUID id PK "client-generated idempotency key"
        UUID from_account_id FK
        UUID to_account_id FK
        DECIMAL amount "CHECK > 0"
        TIMESTAMPTZ created_at
    }
    LEDGER_ENTRIES {
        UUID id PK
        UUID transfer_id FK
        UUID account_id FK
        DECIMAL amount "negative = debit"
        TIMESTAMPTZ created_at
    }
```

## Relationships

| Relationship | Cardinality | Meaning |
|---|---|---|
| customers → accounts | 1 to many | A customer can hold several accounts. |
| accounts → transfers (from) | 1 to many | An account can send many transfers. |
| accounts → transfers (to) | 1 to many | An account can receive many transfers. |
| transfers → ledger_entries | 1 to exactly 2 | Each transfer writes one debit and one credit. |
| accounts → ledger_entries | 1 to many | The ledger is the audit trail of an account's balance. |

## Invariants

- `accounts.balance >= 0`: no overdrafts (CHECK constraint, and the debit is conditional).
- `transfers.from_account_id <> to_account_id`: no transfers to self.
- For every transfer, its two ledger entries sum to 0.
- The sum of all balances never changes; transfers only move money.
