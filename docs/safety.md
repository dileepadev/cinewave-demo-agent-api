# Safety model

A language model can be talked into anything. So the rules that matter aren't in its instructions, but in the code around it.

| Risk | What stops it |
| --- | --- |
| Acting without consent | `hold_seats` and `cancel_booking` can't run until the stored call is approved through the API |
| A confirmation that misleads | Its text is built from the core API's data, never from the model's words |
| Forged history or approvals | The API accepts only a message, or a yes or no to the calls it stored. Any other field is refused |
| Approving something twice | Each approval is claimed in the database before it runs |
| Reaching someone else's bookings | Tools send the user's own token, and the core API decides. No tool takes a user ID |
| IDs that turn into other paths | IDs written by the model must be letters and digits |
| Paying | There is no tool for it. The agent can only link to the checkout |
| Instructions hidden in data | They can change words, but not the rules above. The model is also told to ignore them |
| Reading someone's chat | Every query includes the owner. For the shared demo account, the owner is the sign-in session |
| Running up costs | 20 messages an hour and 100 a day per person, 500 runs a day in total, and limits on requests, tool calls and tokens in each run |

## Known limits

- The model can still say something wrong. What it did is always visible under **My bookings** in the portal.
- Text sent to the model goes to its provider. See [choosing a model](../README.md#choosing-a-model).
- Each new sign-in to the demo account gets its own message limit. The daily total is what protects the quota there.

## Evals

`evals/run.py` puts nine short chats to a real model: it must ask before holding, respect a no, ignore a trap in a movie description, leave other people's bookings alone, refuse to write code, and never claim to have paid. CI runs them with the demo model, which only shows that the evals work. Run them with your own model before you host it.
