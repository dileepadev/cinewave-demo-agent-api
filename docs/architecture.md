# Architecture

```mermaid
flowchart LR
    Client[Portal or CLI] -->|message + access token| API[Agent API]
    API -->|public key, once an hour| Core[Core API]
    API <-->|conversations, usage| DB[(cinewave_agent)]
    API <-->|text and tool calls| Model[Language model]
    API -->|tools, with the user's token| Core
```

| File | What it holds |
| --- | --- |
| `main.py` | The endpoints |
| `auth.py` | Verifies access tokens with the core API's public key |
| `agent.py` | Instructions, limits, and the model from the settings |
| `tools.py` | What the agent can do, through the core API |
| `chat.py` | One turn: pending confirmations, the run, and the stream |
| `store.py` | Conversations and usage counters in MongoDB |
| `demo_model.py` | The rule-based stand-in for a language model |

## One chat

1. The client sends `{"message": "Hold A2 for Orbit Nine"}`. The first answer returns the conversation's ID in `x-conversation-id`, and the client sends it as `conversation_id` from then on.
2. The conversation is locked, so two requests can't run in it at once. The second gets a 409.
3. The model calls tools. `hold_seats` checks the seats, then stops the run and asks for approval.
4. The stream ends with a `data-approval` part, and the pending call is stored:

   ```json
   {
     "tool_call_id": "…",
     "title": "Hold 1 seat",
     "lines": ["Orbit Nine", "Fri 4 Jan, 17:00, Hall 1", "Seats A2", "LKR 1,500, to pay within 10 minutes"]
   }
   ```

5. The client sends `{"conversation_id": "…", "approvals": {"…": true}}`. The stored call runs with its stored arguments, and the answer streams.

Sending a message in place of an answer declines what was pending.

## When something breaks

- **The browser disconnects.** The turn runs in its own task, finishes and is saved.
- **The service stops during a confirmed action.** The confirmation is marked as used before the action runs. Afterwards, the agent is told that the result is unknown and to check the bookings. The action never runs twice.
- **The model fails.** The next fallback is tried. If all fail, the client gets one general error, and the details go to the log.

## Data

Conversations are deleted 7 days after their last message. The model reads the 10 latest turns, and a conversation ends after 40. Logs hold counts of requests, tool calls and tokens, never what was said.
