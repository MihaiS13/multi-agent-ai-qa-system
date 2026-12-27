# Distinguishing authentication input classes

Use this template when designing a login suite. Derive each oracle from the
current cited criteria. The table supplies input classes only.

| Username | Password | Question for the oracle |
|---|---|---|
| Authorized, active | Correct | Which page confirms success? |
| Missing | Otherwise valid | Is the missing username identified? |
| Authorized, active | Missing | Is the missing password identified? |
| Authorized, active | Incorrect, nonempty | How is authentication failure communicated? |
| Locked account | Correct for that account | Is the restriction distinguishable from invalid credentials? |
| Missing | Missing | Is validation precedence documented? |

Use fixture references for account identity. If the last row has no specified
precedence, record the gap. A screenshot of the first message seen during
exploration cannot establish which field the requirement prioritizes.
