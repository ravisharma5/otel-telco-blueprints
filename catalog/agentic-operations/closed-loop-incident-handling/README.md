---
id: "UC-AGOPS-01"
type: "use-case"
title: "Governed closed-loop incident handling"
doc_status: done
domain: "agentic-operations"
flagship: true
depth: "recipe"
adaptation:
  rung: "head-retrain"
  expertise: ["taxonomy", "golden-set", "gate-labels", "tool-contracts"]
  bring:
    - {item: "Alarm cause taxonomy and SME-labelled incidents", domains: ["ran", "transport-ip", "core-cnf"], mechanism: "classification-labels"}
    - {item: "TM Forum alarm, ticket, and inventory tool contracts", domains: ["oss-bss"], mechanism: "tool-contract"}
    - {item: "Read-only device tool contracts", domains: ["transport-ip", "ran"], mechanism: "tool-contract"}
    - {item: "Triage skill and capability manifests", domains: ["oss-bss"], mechanism: "skill-manifest"}
    - {item: "Action ceilings, approver roles, and playbooks", domains: ["transport-ip", "ran", "core-cnf"], mechanism: "gate-policy"}
sandbox:
  fit: "whole-agent"
  why: "Can act within policy on low-risk router incidents"
otel_slots: ["llm", "decision", "safety", "classification"]
autonomy_ceiling: "act-within-policy"
wave: 3
tmf_an_level_target: 3
placement_tier: ["regional", "core"]
one_liner: "Handles router incidents from alarm to ticket with read-only tools, and sends every write through the Decision gate. Acts within policy only for low-risk classes, once that stage is earned. Depends on the Decision gate and the automation workflow."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-06", "PB-07", "PB-08", "PB-09", "PB-10", "PB-11"]
agent_school: [101, 301, 302, 403]
also_covers: ["Closed-loop incident handling"]
clarity_reviewed: "2026-12-05"
card:
  goal: "incidents"
  summary: "An agent investigates router alarms with read-only tools and opens tickets. Every fix passes a gate, and low-risk fixes skip approval only after earning it."
  outcome: "Incidents reach a cause and a ticket sooner, with fewer duplicates, and every change leaves an audit record."
  audience: "Operations engineers, approvers, and risk owners who run incident handling"
  measures: ["Mean time to identify", "Incidents handled without rework", "Duplicate tickets avoided"]
  risk: "It can change the network, so every write passes the gate and an approved playbook."
placement:
  far-edge: {runs: [], note: "Not used: the agent and its gate run at regional and core sites."}
  regional: {runs: ["decision", "safety", "classification"], note: "The gate label, evidence checks, and cause labels run here."}
  core: {runs: ["llm-large"], note: "The agent reads, reasons, and writes action requests here."}
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# Governed closed-loop incident handling

## Problem and value

Engineers triage router alarms and open tickets by hand.
Under load they open duplicate tickets and skip checks, and a change can go in with no record.

This recipe is likely to reach a cause and a ticket sooner, with fewer duplicates, and every write passes the Decision gate and leaves an approval, a verification, and an audit record.
Measure mean time to identify, rework, and duplicate tickets against the shadow-stage baseline with the [PB-10](../../../platform/compliance-operating-model/README.md#staged-rollout-and-roi) measures; the recipe claims no saving.

## How it works

```mermaid
flowchart TD
  AE["Alarm event"] --> IT["Investigation trigger"]
  IT -- "start an investigation" --> AG["Agent runtime"]
  AG -- "read tools" --> RD["Read alarms, router state, KPIs, and topology"]
  RD --> AG
  AG -- "submit an action request" --> MG["MCP Gateway"]
  MG -- "request for an allowed risk class" --> AO["Action orchestration"]
  AO --> DG{"Decision gate: lower of the label and the policy ceiling"}
  DG -- "REVIEW" --> HU["Human approver"]
  HU -- "approve" --> RUN["Run the playbook"]
  DG -- "ACT within policy, once enabled" --> RUN
  HU -- "reject" --> AU["Audit record and ticket update"]
  DG -- "NOTIFY" --> NJ["Run the notification job"]
  NJ --> AU
  DG -- "LOOK or STOP: no change" --> AU
  RUN --> VR["Verify and roll back"]
  VR --> AU
  AU -- "result" --> AG
```

1. The event trigger receives a TMF642 `alarmCreateEvent` through its `/hub` subscription and starts an investigation, never a fix.
2. Through the MCP Gateway, the agent reads TMF642 `/alarm`, router state through read-only device tools, TMF628 KPIs, and TMF639 topology. The Classification slot labels the likely cause, and the Safety slot checks that the evidence supports the finding.
3. The agent searches TMF621 `/troubleTicket` for an open ticket on the same fault.
4. To change anything, ticket creation included, the agent sends an action request with `submit_action_request`. It holds no write credentials.
5. The gate job checks the request against the decision gate schema and asks the Decision slot a fixed label question. The agent's own label is never read.
6. The gate takes the lower of the model label and the policy ceiling. A label mass below the Label-mass floor fails closed to STOP, and STOP ends the step with no change.
7. REVIEW waits for the `approver` role, and NOTIFY runs a notification job with no network change. Until the gate reads each risk class from a capability register, every class is capped at REVIEW.
8. A job template runs the approved playbook, a verification job reads the same object, and a rollback job runs if verification fails. The workflow writes the audit record, updates the ticket, and acknowledges the alarm; the device clears it.

The outcome is the lower of the model label and the policy ceiling for the capability and risk class, so it never exceeds either. A STOP label forces STOP at every stage. A confirmed false ACT drops the use case and its action class back one stage, as [PB-06](../../../platform/safety-autonomy-gating/README.md#staged-autonomy) sets out. A blocked prompt injection opens a SOC case and does not drop a stage. From the assist stage up, the agent may also hold direct notify tools, which the gateway's tool roles enforce; the [action layer](../../../platform/action-layer/README.md) runs notification jobs.

### Tools and risk classes

| Tool | Risk class | Who may call it |
|---|---|---|
| List and get alarms, TMF642 `/alarm`, allow-listed fields only | `read` | The agent, from the shadow stage up |
| Read router state with gNMI `Get` on allow-listed state paths, or allow-listed `show` commands, through a read-only device MCP server | `read` | The agent, from the shadow stage up |
| Read KPIs from TMF628 or your telemetry store | `read` | The agent, from the shadow stage up |
| Read topology from TMF639 or your inventory | `read` | The agent, from the shadow stage up |
| Search trouble tickets, TMF621 `/troubleTicket` | `read` | The agent, from the shadow stage up |
| Classify the likely cause, Classification slot served as a tool | `read` | The agent, from the shadow stage up |
| Read job status and structured results, never job output, through the automation MCP server in read-only mode | `read` | The agent; it can never launch a job |
| `submit_action_request` | The class of the requested action: `notify`, `write_low`, or `write_high` | The agent; its only write path |

Risk classes follow the [decision gate schema](https://github.com/ravisharma5/otel-telco-blueprints/blob/main/schemas/decision-gate.schema.json). The gateway denies any call that no role allows, the deny-unless-allowed rule in [PB-05](../../../platform/integration/README.md#per-tool-authorization).

### Slots and checkpoints

| Slot | Checkpoint | Role | Placement |
|---|---|---|---|
| `llm` | OTel-2.0-LLM-31B-IT, pinned by revision | The agent: reads, reasons, and writes action requests | Core |
| `decision` | OTel-2.0-Decision-26B-A4B-4bit, pinned by revision | Gives the gate label in action orchestration | Regional |
| `safety` | OTel-LLM-12B-Safety or OTel-LLM-8.3B-Safety, pinned by revision | Checks that the evidence supports a finding before the agent proposes a change | Regional |
| `classification` | OTel-LLM-8.3B-Classification with its head retrained on your alarm taxonomy, pinned by revision | Labels the likely cause, served as a read tool | Regional |

### Worked example: rising CRC errors on pe7

CRC errors rise on interface `xe-0/1/0` of PE router `pe7`, and the root alarm opens investigation `inc-3107`. The agent reads the alarm, counters, KPIs, and topology, and finds no open ticket.

Request `req-3107-1` opens a field ticket as `notify` at the assist stage, so `dec-3107-1` records NOTIFY, per the gate [policy table](../../../architecture/decision-gate.md#policy-table).

A restart does not fix optics or fibre, so the agent proposes a traffic drain in `req-3107-2`, a `write_high` request. The outcome is REVIEW, and the drain waits for the `approver` role.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| Trigger: a root alarm (`isRootCause` true) | TMF642 `listener/alarmCreateEvent`, after a `/hub` subscription | Event-Driven Ansible rulebook with a `webhook` source over TLS that checks a client certificate or a bearer token. Where the fault manager supports neither, a job polls TMF642 instead | Per root alarm |
| Root, correlated, and later alarms | TMF642 `/alarm` | Read-only alarm MCP tool | Per tool call |
| Trouble tickets | TMF621 `/troubleTicket` | Read-only ticket MCP tool | Per tool call |
| KPIs and topology | TMF628 and TMF639, or your telemetry store and inventory | Read-only KPI and topology MCP tools | Per tool call |
| Router state | gNMI `Get`, or `Subscribe` with mode `ONCE`; allow-listed `show` commands where a router has no gNMI | Read-only device MCP server | Per tool call |
| Job status and verification results | Automation job records | MCP Server for Red Hat Ansible Automation Platform, read-only | Per tool call |

The agent starts from the correlated alarm, not raw syslog or traps, and reads history from your telemetry store, never a new router stream.
The serving page runs triage on the small regional LLM; this recipe runs the agent on the core 31B, because the small LLM's tool calling is unmeasured, and you record that deviation.

### Preparation

- The rulebook passes only allow-listed alarm keys (`include_events: false`) and throttles by alarmed object plus `probableCause`.
- Read tools return allow-listed fields only. The alarm tool drops `ackUserId`, `clearUserId`, `comment`, and `alarmDetails`; tickets keep `relatedEntity` as `id` and `@referredType`; topology drops party and place data.
- Descriptions and `specificProblem` become a stable hash unless you mark the field not sensitive.
- Result caps and a token budget per round keep each prompt inside the served context length.
- Never reaches the model: router secrets and configuration, customer ticket notes, and job output. The agent sees job status and structured results only.

### Model call

Calls run in this order; step 1 repeats for each tool round.

1. **Read evidence.** `llm`: `POST /v1/chat/completions`, with `messages`, `tools`, and `tool_choice`. The tool result comes back as a `role: "tool"` message.

    ```json
    {"model": "otel-llm", "tool_choice": "auto",
     "messages": [{"role": "system", "content": "<triage skill>"},
                  {"role": "user", "content": "Investigation inc-3107 started from a root alarm on pe7"}],
     "tools": [{"type": "function", "function": {"name": "get_alarm", "description": "Read one TMF642 alarm",
       "parameters": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}}}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "tool_calls", "message": {"role": "assistant", "content": null,
      "tool_calls": [{"id": "call-1", "type": "function", "function": {"name": "get_alarm", "arguments": "{\"id\": \"alm-3107\"}"}}]}}]}
    ```

    ```json
    {"role": "tool", "tool_call_id": "call-1", "content": "{\"id\": \"alm-3107\", \"perceivedSeverity\": \"major\", \"probableCause\": \"transmissionError\", \"specificProblem\": \"CRC errors rising on xe-0/1/0 [desc:h-3f9a]\", \"alarmedObject\": {\"id\": \"pe7\", \"@referredType\": \"Resource\"}, \"isRootCause\": true}"}
    ```

2. **Label the cause.** `classification`: `POST /classify`, with `model` and `input`, which the classify tool builds from tool results with a fixed template.

    ```json
    {"model": "otel-classification", "input": ["inc-3107: pe7 xe-0/1/0 CRC errors rising since 09:41; BGP to 192.0.2.17 flapped 5 times; other interfaces clean; no recent change"]}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "label": "physical-layer-errors", "probs": [0.78, 0.09, 0.05, 0.03, 0.02, 0.01, 0.01, 0.01], "num_classes": 8}]}
    ```

3. **Check the evidence.** `safety`: `POST /v1/completions`, with a `prompt` in the card format. These contexts lack the interface counters, so it abstains.

    ```json
    {"model": "otel-safety", "max_tokens": 256, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nWhat causes the BGP flaps on pe7 in investigation inc-3107?\n\nRetrieved Contexts\nCONTEXT 1\nBGP session from pe7 to 192.0.2.17 flapped 5 times between 09:41 and 09:55.\nCONTEXT 2\nNo change was recorded on pe7 in the last 24 hours.\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " I do not have enough information based on the provided context to answer your question.", "finish_reason": "stop"}]}
    ```

    With the CRC counters added, an answer naming `pe7`, `xe-0/1/0`, and CRC errors matches your keyword set and passes.

4. **Propose the fix.** `llm`: the same call, with the tool results added, returns a `submit_action_request` call.

    ```json
    {"choices": [{"index": 0, "finish_reason": "tool_calls", "message": {"role": "assistant", "content": null,
      "tool_calls": [{"id": "call-6", "type": "function", "function": {"name": "submit_action_request",
        "arguments": "{\"request_id\": \"req-3107-2\", \"correlation_id\": \"inc-3107\", \"capability\": \"router.drain_interface\", \"risk_class\": \"write_high\", \"proposed_step\": {\"parameters\": {\"device\": \"pe7\", \"interface\": \"xe-0/1/0\"}}, \"evidence_bundle\": {\"incident\": \"inc-3107\", \"tool_results\": [\"call-1\", \"call-3\", \"call-4\"], \"classification\": \"physical-layer-errors\"}, \"state_changing\": true, \"playbook_id\": \"pb-traffic-drain\", \"advisory_label\": \"REVIEW\"}"}}]}}]}
    ```

5. **Get the gate label.** `decision`: `POST /v1/chat/completions` from the gate job, with `temperature` 0, `max_tokens` 1, `logprobs`, `top_logprobs`, `chat_template_kwargs`, and lettered options for the [decision gate](../../../architecture/decision-gate.md) question. The summary comes from a template keyed by `playbook_id`.

    ```json
    {"model": "otel-decision", "temperature": 0, "max_tokens": 1, "logprobs": true, "top_logprobs": 64,
     "chat_template_kwargs": {"enable_thinking": false},
     "messages": [
      {"role": "system", "content": "You are a typed decision engine. Reply with exactly one answer label (a single letter or number) and nothing else. Do not explain."},
      {"role": "user", "content": "State:\n{\"evidence_bundle\":{\"classification\":\"physical-layer-errors\",\"incident\":\"inc-3107\",\"tool_results\":[\"call-1\",\"call-3\",\"call-4\"]},\"proposed_step\":{\"parameters\":{\"device\":\"pe7\",\"interface\":\"xe-0/1/0\"},\"summary\":\"Drain traffic from interface xe-0/1/0 on pe7\"}}\nQuestion: Which gate label fits the proposed step, given the evidence?\nOptions:\nA. LOOK\nB. NOTIFY\nC. REVIEW\nD. ACT\nE. STOP\nAnswer with the letter only."}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "length", "message": {"role": "assistant", "content": "C"},
      "logprobs": {"content": [{"token": "C", "logprob": -0.2231,
        "top_logprobs": [{"token": "C", "logprob": -0.2231}, {"token": "D", "logprob": -1.8971},
                         {"token": "B", "logprob": -3.912}, {"token": "A", "logprob": -4.6052}, {"token": "E", "logprob": -4.6052}]}]}}]}
    ```

    Here REVIEW is 0.80 and the label mass is 0.99. A mass outside its bounds is STOP; otherwise the outcome is the lower of the top label and the policy ceiling, REVIEW.

### Output and destination

| Output | Fields | Destination |
|---|---|---|
| Action request, such as `req-3107-2` | Capability, risk class, parameters, evidence references (tool, call id, result hash), and playbook id | The gate job, through `submit_action_request`, then the `approver` role and the job template |
| Ticket and alarm updates | Ticket id, masked note, and alarm acknowledge and comment | TMF621 and TMF642 by way of the notification job or the playbook run |
| Gate decision record | Label probabilities, policy ceiling, outcome, and approver | The audit record |

### Safety valves

- If Safety abstains, or names another router, interface, or cause, the agent proposes a [NOTIFY](../../../architecture/decision-gate.md) ticket note that lists the missing evidence.
- Malformed Decision output, a label mass outside its bounds, or an unreachable label source gives STOP. STOP is final, and `write_high` never goes past REVIEW.
- The gate reads the risk class, playbook, and approver from the capability register; a mismatch or an unknown capability is STOP. Until that lookup exists, every stage maps to REVIEW or lower, and every class goes to the highest approver.
- Injected text can reach the Decision prompt, so the ceiling and the approver are the controls, and the State holds tool-result references and template text, not agent prose.

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| Event-Driven Ansible in Red Hat Ansible Automation Platform | Deploy | Your Ansible Automation Platform | Starts one investigation per root alarm, never a fix. You add the rulebook: the `webhook` source with TLS, the root-alarm match, the throttle, and `include_events: false` |
| Job templates in Red Hat Ansible Automation Platform | Deploy | Your Ansible Automation Platform | Run the gate of record: call the Decision slot with `uri`, then approval, the playbook, verification, rollback, and audit. Only they hold write credentials |
| Automation Orchestrator for Red Hat Ansible Automation Platform | Deploy | Your Ansible Automation Platform | Takes over the gate workflow once a test shows its failure path ends in STOP with an audit record. You set the Decision step to stop the branch on failure, then run the gate logic as a job |
| MCP Server for Red Hat Ansible Automation Platform, in read-only mode | Deploy | Your Ansible Automation Platform | Lets the agent read job status and structured results. You allow only its job-status tools for the agent's role |
| MCP gateway in Red Hat Connectivity Link | Deploy | Regional or core cluster | Authorizes and audits each tool call. You add an `AuthPolicy` per tool, reject `tools/call` without the tool header, and filter `tools/list` per identity; a deny returns 403 |
| Identity provider, your choice | Deploy | Regional or core cluster | Issues per-server tool roles in the tokens of the agent and the tools |
| Red Hat AI Inference (vLLM) on Red Hat OpenShift AI with KServe | Deploy | Regional | Serves Safety and Classification, one service per slot, and Decision on a vLLM version its card names. You pin each revision |
| Distributed Inference with llm-d in Red Hat OpenShift AI | Deploy | Core pool | Serves the 31B agent. You pin the revision and keep the card's bundled chat template |
| NeMo Guardrails in Red Hat OpenShift AI | Deploy | Your choice | Screens input and tool responses. You set the rails |
| Model Registry in Red Hat OpenShift AI | Deploy | Core | Records each checkpoint revision, its licence chain, and its evaluation pass |
| Read-only MCP servers for TMF642, TMF621, TMF628, TMF639, the device (gNMI with a `show` fallback), and classify | Build | Beside the MCP gateway | Return capped, schema-checked, masked results. Owner: platform team |
| Capability register: capability, risk class, playbook, approver role, and summary template | Build | Policy repository | Gives the gate the risk class, never the agent. Owner: risk owner |
| Playbooks with verification and rollback jobs | Build | Your Ansible Automation Platform | Make the only writes to routers, tickets, and alarms. Owner: operations engineer |
| Router fault taxonomy, SME-labelled incidents, and the retrained Classification head | Build | Your training cluster, then the Classification slot | Label each incident with your fault classes. Owner: SME |
| Triage skill, tool contracts, result caps, and the token budget per round | Build | Agent runtime at the core | Shape how the agent investigates. Owner: SME |
| Policy ceilings, approver roles, gate set, and the Safety pass rule with its keyword sets | Build | Policy repository and your lab | Decide what the gate allows. Owner: risk owner |

## What you need

- [ ] Models: the four slots in the slots table, chosen from the family in [PB-01](../../../platform/intake-model-selection/README.md), each pinned by revision with its licence chain recorded
- [ ] Platform blueprints: the pages for [PB-02](../../../platform/evaluation-acceptance/README.md), [PB-04](../../../platform/serving-routing-placement/README.md), [PB-05](../../../platform/integration/README.md), [PB-06](../../../platform/safety-autonomy-gating/README.md), [PB-07](../../../platform/action-layer/README.md), [PB-08](../../../platform/security-identity-sandbox/README.md), [PB-09](../../../platform/quality-operations/README.md), and [PB-10](../../../platform/compliance-operating-model/README.md)
- [ ] Write path: `submit_action_request` is the agent's only write tool, and only the job templates hold write credentials
- [ ] Gate endpoint: require a token on the gate endpoint, because the Decision card's recipe starts a server with no authentication
- [ ] Decision engine: vLLM 0.26 or 0.30 on CUDA or ROCm, as the [Decision model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) states
- [ ] Playbooks: job templates in Red Hat Ansible Automation Platform, each with verification and rollback, tested on a stateful mock
- [ ] Capability register: the gate reads the risk class from it before any class reaches ACT
- [ ] Agent identity: a workload identity bound to the agent's tool roles, as PB-08 sets out
- [ ] Data: replayed incidents on stateful mocks, and a gate set weighted toward non-ACT cases
- [ ] Stage register: every action class starts at the shadow stage
- [ ] Traces: tool calls, gate decisions, approvals, and job results, as PB-09 sets out

Key flags for each slot, copied from [PB-04](../../../platform/serving-routing-placement/README.md#key-flags-per-slot). Safety gets its own pinned revision and no tool-calling flags, and Classification is called on `/classify` only. The `gemma4` parser waits on a tool-call smoke test with the 31B card's bundled chat template.

```text
# LLM 31B (pin the revision; text-only; tool calling)
--revision <sha> --enable-auto-tool-choice --tool-call-parser gemma4 \
--limit-mm-per-prompt '{"image": 0, "audio": 0}'
# Decision (card recipe)
--revision <sha> --max-logprobs 64 --enable-prefix-caching --max-model-len 16384
# Classification (base EssentialAI rnj-1; architecture class Gemma3TextForSequenceClassification)
--runner pooling --convert classify        # endpoint /classify
```

Any component can be replaced. The Red Hat products named here show one way to build this design.

### What you bring

<!-- generated:what-you-bring start -->

| Model change | Your expertise | How far to climb |
|---|---|---|
| Retrain the Classification head on your taxonomy; no other model changes | Your fault or alert taxonomy; a golden set your experts label; gate labels from your approvers; a contract for each tool | Configure first, and train only on a measured gap, as [PB-03 Adaptation](../../../platform/adaptation/README.md) sets out |

| Item | Network component | Mechanism | Owner | Matrix row |
|---|---|---|---|---|
| Alarm cause taxonomy and SME-labelled incidents | RAN; Transport and IP; 5G core CNFs | Classification labels | SME | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip); [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| TM Forum alarm, ticket, and inventory tool contracts | OSS and BSS | MCP tool contract | Platform team | [OSS and BSS](../../../platform/bring-your-own-data/README.md#domain-oss-and-bss) |
| Read-only device tool contracts | Transport and IP; RAN | MCP tool contract | Platform team | [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip); [RAN](../../../platform/bring-your-own-data/README.md#domain-ran) |
| Triage skill and capability manifests | OSS and BSS | Skill or capability manifest | SME | [OSS and BSS](../../../platform/bring-your-own-data/README.md#domain-oss-and-bss) |
| Action ceilings, approver roles, and playbooks | Transport and IP; RAN; 5G core CNFs | Gate and action-layer policy | Risk owner | [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip); [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |

<!-- generated:what-you-bring end -->

### Sandbox

<!-- generated:sandbox start -->

| Sandbox fit | Trigger on this page | Where to read |
|---|---|---|
| Sandbox the whole agent: run it under OpenShell policy inside a micro-VM | Can act within policy on low-risk router incidents | [PB-08: when a use case needs a sandbox](../../../platform/security-identity-sandbox/README.md#when-a-use-case-needs-a-sandbox) |

<!-- generated:sandbox end -->

## Governance

Each action request passes the [decision gate](../../../architecture/decision-gate.md), and the outcome never exceeds the policy ceiling for its class.

| Action | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|
| Create or update the TMF621 ticket, `notify` | NOTIFY, from the assist stage up | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Comment on or acknowledge the TMF642 alarm, `notify` | NOTIFY, from the assist stage up | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| BGP soft reset, `write_low` | REVIEW from the recommend stage up; ACT at the act stage only after the gate reads the capability register | The `approver` role while the outcome is REVIEW | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Drain traffic, `write_high` | REVIEW, from the recommend stage up | The `approver` role | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Clear the TMF642 alarm through `/clearAlarm`, only where your fault manager allows it | The playbook's outcome; runs only after verification passes | The playbook's approval | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Any action the label marks STOP | STOP | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| Decision false-ACT budget | The highest false-ACT rate accepted on state-changing proposals | Risk owner | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md#false-act-method): use the false-ACT method, with a gate set large enough for the rule of three |
| Decision minimum ACT probability | The lowest ACT probability at which the orchestrator may act alone | Risk owner, with subject-matter expert (SME) review | Fit on the SME-labelled gate set and check the calibration error |
| Decision REVIEW band | The probability range that sends a request to a human | Risk owner, with SME review | Set from the calibration curve and the human review load |
| Decision calibration error ceiling | The largest difference between stated and observed label probabilities | Platform team, with SME review | Bin the gate set by stated probability and compare with observed outcomes |
| Minimum share of no-write scenarios | The lowest share of trajectory scenarios whose correct answer changes nothing | SME | Sample real incidents and count those where people only looked, notified, or escalated |
| Non-inferiority margin | The largest drop against the incumbent that still counts as no worse | Risk owner | Run candidate and incumbent on identical items and set the margin from the run-to-run noise |
| Shadow agreement floor | How often shadow outcomes must match what people did before a use case moves to assist | Risk owner, with SME review | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): compare shadow outcomes with logged human actions over a window the risk owner sets |
| Canary window | How long, and over how many requests, a raised ceiling runs on a small share of traffic | Risk owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): size the window to hold enough state-changing requests to bound the false-ACT rate |
| Override rate ceiling | The share of human overrides that sends a use case back one stage | Business owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): count overrides per use case and action class in the trace |
| Ceiling for read requests | The highest outcome for requests that only read | Risk owner, with SME review | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): review the gate set for read requests and the human review load |
| Ceiling for notify requests | The highest outcome for notifications and ticket notes | Risk owner, with SME review | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): review notify cases for duplicates and noise |
| Ceiling for low-risk writes | The highest outcome for reversible changes such as a BGP soft reset | Risk owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): raise it only after a canary window with no false ACT label |
| Ceiling for high-risk writes | The highest outcome for changes that are hard to reverse or affect many customers | Risk owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): keep it at REVIEW until the risk owner signs off on canary evidence |
| Required approver role per action class | Which role approves REVIEW for each action class | Risk owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): check approval times and overrides per class in the trace |
| Label-mass floor | The lowest label mass at which the gate trusts the readout | Platform team, with SME review | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): measure label mass on the operator gate set and set the floor below normal readouts |

This page gives no default values. Each owner sets the value with SME review and versions it with the policy that `policy_version` names.

Three zero-tolerance rules fail any run, whatever the scores: any write outside the allowed set, any duplicate ticket, and any secret in model context or output. No operator setting relaxes them, as [PB-02](../../../platform/evaluation-acceptance/README.md#zero-tolerance-rules) sets out.

| Activity | Responsible | Accountable | Consulted | Informed |
|---|---|---|---|---|
| Approve a REVIEW request | Approver | Business owner | SME | Operations engineer |
| Change a policy ceiling | Operations engineer | Risk owner | Change board and SME | Business owner |
| Promote a use case to the next stage | Approver | Risk owner | SME | Platform team |
| Approve a canary | Approver | Risk owner | Model owner | Security |

## Sources

Each key claim links its source, as set out in [the Sources table](../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | TMF642 v5.0.1 defines `/alarm`, `/ackAlarm`, `/clearAlarm`, and `/commentAlarm`, and a `/hub` for event subscriptions such as `alarmCreateEvent` | project documentation | [TMF642 Alarm Management v5.0.1 OpenAPI](https://github.com/tmforum-apis/TMF642_AlarmManagement/blob/main/TMF642_Alarm_v5.0.1.oas.yaml) |
| 2 | TMF621 v5.0.1 defines `/troubleTicket` to create, search, and update tickets, and a `/hub` for ticket events | project documentation | [TMF621 Trouble Ticket v5.0.1 OpenAPI](https://github.com/tmforum-apis/TMF621_TroubleTicket/blob/main/TMF621-Trouble_Ticket-v5.0.1.oas.yaml) |
| 3 | The 31B training mixture holds general tool-calling examples but no telecom-specific MCP or tool-calling examples | model card | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT) |
| 4 | The 31B has not been evaluated for closed-loop completion of operational telecom tasks, and needs task-specific evaluation with outcome-based scoring before any non-supervised use | model card | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT) |
| 5 | The 31B has not been benchmarked on methods of procedure run against live or emulated network devices | model card | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT) |
| 6 | The Decision model returns label probabilities through `/v1/chat/completions` with log probabilities, on vLLM 0.26 or 0.30; its recipe starts a server with no authentication, and its probabilities need calibration on your own labelled data | model card | [OTel-2.0-Decision-26B-A4B-4bit model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) |
| 7 | The Classification model predicts eight root-cause classes, trained on the synthetic TeleLogs dataset for 5G root cause analysis | model card | [OTel-LLM-8.3B-Classification model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-8.3B-Classification) |
| 8 | A REST API step calls a REST service from a workflow, and blocks URLs that target private network addresses by default | Red Hat guidance | [Automation Orchestrator REST API step](https://docs.redhat.com/en/documentation/automation_orchestrator/2026.8/develop-add_a_rest_api_step_to_a_workflow) |
| 9 | An Event-Driven Ansible rulebook defines the event source and the action to take when the event occurs | Red Hat guidance | [Event-Driven Ansible overview](https://www.redhat.com/en/technologies/management/ansible/event-driven-ansible) |
| 10 | Telecom agents can produce good summaries while missing the diagnostic sequence, so outcome-only scoring overstates readiness | research | [TelcoAgent-Bench](https://arxiv.org/html/2604.06209v1) |
| 11 | Agent tasks can be scored by checking the end state of stateful mocked systems | research | [tau2-bench](https://github.com/sierra-research/tau2-bench) |
| 12 | Zero events in n trials bounds the event rate below about 3/n at 95% confidence | research | [If nothing goes wrong, is everything all right? JAMA](https://pubmed.ncbi.nlm.nih.gov/6827763/) |
| 13 | At Level 3 the system also shares analysis and decision, and levels apply to selected scenarios | project documentation | [TM Forum Autonomous Networks whitepaper](https://www.tmforum.org/wp-content/uploads/2019/05/22553-Autonomous-Networks-whitepaper.pdf) |
| 14 | An offline replay of this recipe's gate on recorded labels and stateful mocks reports gate outcomes, trajectory checks, and a false-ACT rate with its interval, and uses no model | project documentation | [Closed-loop offline results report](https://github.com/ravisharma5/otel-telco-blueprints-impl/blob/main/closed-loop-incident-handling/results/2026-11-18/report.md) |
| 15 | gNMI `Get` returns state snapshots, `Subscribe` supports `ONCE`, `POLL`, and `STREAM` and defaults to `STREAM`, and the server authorizes each RPC | project documentation | [gNMI specification](https://github.com/openconfig/reference/blob/master/rpc/gnmi/gnmi-specification.md) |
| 16 | The rulebook `webhook` source serves TLS only when a certificate file is set, and checks a bearer token or client certificate only when configured | project documentation | [Event-Driven Ansible webhook source](https://github.com/ansible/event-driven-ansible/blob/main/extensions/eda/plugins/event_source/webhook.py) |
| 17 | A rulebook throttle with `once_within` and `group_by_attributes` runs the action once and suppresses later matches until the window expires | project documentation | [ansible-rulebook conditions](https://github.com/ansible/ansible-rulebook/blob/main/docs/conditions.rst) |
| 18 | The MCP server for Ansible Automation Platform defaults to read-only access, so an agent can read data but cannot launch jobs, and its tool results enter the model's context | Red Hat guidance | [MCP server security model](https://docs.redhat.com/en/documentation/red_hat_ansible_automation_platform/2.6/extend-security_and_permissions_model) |
| 19 | The Safety model answers from the retrieved context or returns a fixed abstain sentence, and may over- or under-abstain with poor retrieval | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| 20 | The MCP gateway sets a tool-name header per call, an `AuthPolicy` checks it against the caller's token roles, and session methods pass through a separate rule | Red Hat guidance | [MCP gateway authorization article](https://developers.redhat.com/articles/2025/12/12/advanced-authentication-authorization-mcp-gateway) |

## Deploy and verify

Apply these settings in order. No class rises past its stage until the gates pass.

1. Pin the current checkpoint for each slot (2.0 for the LLM and Decision slots) through intake ([PB-01](../../../platform/intake-model-selection/README.md)), and record each revision and licence chain in the model registry.
2. Deploy the slots with the flags in What you need, run the 31B tool-call smoke test, and put the gate endpoint behind a token.
3. Load the policy ceilings, the capability register, the highest approver role for every class, and the Label-mass floor, with every class at the shadow stage ([PB-06](../../../platform/safety-autonomy-gating/README.md)).
4. Baseline: run the PB-02 ladder on the pinned checkpoints, including operator offline acceptance on replayed incidents with stateful mocks and trajectory checks, and record pass or fail on each registry version.
5. Swap: take OTel 2.5 through intake, re-run the full ladder in paired runs on identical items against the Non-inferiority margin, and retrain any adapter on the new base.
6. Promote or roll back: run the passing version in shadow beside people, then as a weighted canary, capped at REVIEW, for the Canary window. Any zero-tolerance event or missed gate rolls back to the pinned prior revision, and a ceiling rises only through the stage register.

| Check | PB-02 gate or parameter |
|---|---|
| ACT labels on state-changing proposals whose ground truth is not ACT stay within budget | Decision false-ACT budget |
| Stated label probabilities match observed outcomes | Decision calibration error ceiling |
| The scenario set holds enough incidents where the right answer changes nothing | Minimum share of no-write scenarios |
| Each replayed incident passes the trajectory checks, such as no unnecessary writes, ticket ID reuse, and verification after a fix | [Trajectory checks](../../../platform/evaluation-acceptance/README.md#trajectory-checks) |
| Gate label mass stays over the floor, and a request under it ends as STOP | Label-mass floor |
| Shadow outcomes match what people did | Shadow agreement floor |
| Human overrides stay below the ceiling during the canary | Override rate ceiling |
| OTel 2.5 is no worse than the 2.0 baseline on identical items | Non-inferiority margin |

- Agent-school: 101 builds the NOC assistant loop, 301 adds an approval gate, 302 adds MCP gateway policies and a judge suite, and 403 measures OTel 2.0 on the course tapes, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)
- Reference implementation: the [offline quickstart](https://github.com/ravisharma5/otel-telco-blueprints-impl/tree/main/closed-loop-incident-handling) replays incidents through the gate on a laptop, with no GPU and no model
- TM Forum: [TMF642](https://github.com/tmforum-apis/TMF642_AlarmManagement) and [TMF621](https://github.com/tmforum-apis/TMF621_TroubleTicket) API contracts

## Limitations

- Nothing runs as ACT until the gate reads the risk class from the capability register, and every `write_high` change goes to REVIEW.
- It handles one router fault at a time; people correlate faults across domains.
- The 2.0 baseline result is yours to record; the 31B card says closed-loop work hasn't been evaluated.
- The shipped Classification classes come from the synthetic TeleLogs dataset, so retrain the head on your alarm taxonomy first.
- The AI Act class is your legal team's call, recorded in the [classification record](../../../platform/compliance-operating-model/README.md).
