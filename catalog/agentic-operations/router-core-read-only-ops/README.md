---
id: "UC-AGOPS-02"
type: "use-case"
title: "Read-only router and 5G core operations"
doc_status: done
domain: "agentic-operations"
flagship: false
depth: "entry"
adaptation:
  rung: "skills"
  expertise: ["golden-set", "gate-labels", "tool-contracts"]
  bring:
    - {item: "gNMI Get and Subscribe read tool contracts", domains: ["transport-ip"], mechanism: "tool-contract"}
    - {item: "NWDAF analytics and subscription read tools", domains: ["core-cnf"], mechanism: "tool-contract"}
    - {item: "Read-only manifests for router and core tools", domains: ["transport-ip", "core-cnf"], mechanism: "skill-manifest"}
    - {item: "Read-only ceilings and the routing threshold", domains: ["transport-ip", "core-cnf"], mechanism: "gate-policy"}
sandbox:
  fit: "none"
  why: "Calls read-only router and core tools; the agent runs no code"
otel_slots: ["llm", "decision", "safety"]
autonomy_ceiling: "inform"
wave: 2
placement_tier: ["regional", "core"]
one_liner: "Answers operations questions about routers and the 5G core by calling read-only tools and citing what each tool returned. Informs only and holds no write tools. Depends on read-only tool manifests and the deny-unless-allowed rule at the tool gateway."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-06", "PB-08", "PB-09", "PB-11"]
clarity_reviewed: "2026-12-05"
agent_school: [101, 401]
card:
  goal: "incidents"
  summary: "An agent reads router state, network analytics, and subscription data through read-only tools, and answers with the output it read."
  outcome: "Engineers get the state of a router or a core function in one answer, without logging in to each system."
  audience: "Router and 5G core operations engineers, platform teams, and data protection officers"
  measures: ["Time to answer a state question", "Answers confirmed by an engineer"]
  risk: "A wrong reading could mislead an engineer, so each answer cites the tool output."
placement:
  far-edge: {runs: [], note: "Not used: the agent and its tools run at regional and core sites."}
  regional: {runs: ["decision", "safety", "llm-small"], note: "The Decision routing label, the Safety check, and the small LLM run here."}
  core: {runs: ["llm-large"], note: "The large LLM handles the questions the Decision slot routes up."}
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# Read-only router and 5G core operations

## Problem and value

Engineers answer questions such as "is this BGP session up" or "is the SMF set loaded" by logging in to each system.

An agent with read-only tools is likely to answer such questions faster, in one reply that cites each tool result, and it holds no write tools, so it can't change a router or a core function.
Measure time to answer a state question and the share of answers an engineer confirms against a shadow-stage baseline; the entry claims no saving.

## How it works

1. The chat front end swaps subscriber identifiers for handles. If it finds a number or name it cannot classify, it rejects the question.
2. The Decision slot routes the question. Simple reads go to the small LLM at the regional site, and questions that need reasoning across systems go to the large LLM at the core.
3. The LLM calls read-only tools through the MCP gateway for router state, NF load or slice load, and subscription fields by handle.
4. Each tool caps its result, and the router tool strips secret leaves, such as BGP session keys.
5. The Safety slot answers the same question from the same tool results.
6. The LLM writes a cited answer. A comparator drops any value Safety's answer does not mention, and any disagreement makes the agent abstain and list the tools it called.

### Worked example: one router and one analytics question

An engineer asks whether the BGP session from `pe-12` to 198.51.100.9 is up and whether SMF set `smf-set-east` is loaded. The small LLM reads the neighbour state and the load of each SMF instance. The answer cites both results and drops the prefix count, which Safety did not mention.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| Engineer's question | Chat text | Chat front end, your choice, which swaps identifiers for handles | Per question |
| Router state | gNMI `Get`, or `Subscribe` with mode `ONCE` for larger reads, on OpenConfig state paths; allow-listed `show` commands where a router has no gNMI | Read-only router MCP server with a client certificate and a read-only user | Per tool call |
| NF load and slice load | TS 23.288 analytics through `GET /analytics` with `NF_LOAD` or `LOAD_LEVEL_INFORMATION`, or TS 28.552 counters in your performance store | Read-only analytics MCP server on the path your core security allows | Per tool call |
| Subscription data | Allow-listed access and mobility, slice, and session fields | Read-only subscription MCP server through your provisioning system or the UDM | Per tool call |

The analytics tool uses one of four paths: an NF consumer the NWDAF vendor accepts, the NEF for slice load only, an analytics store you run, or TS 28.552 counters, which are also the classic baseline.
The subscription tool never reads the UDR directly or authentication data, and the router tool opens no streaming subscription.

### Preparation

- The front end swaps MSISDN, SUPI, IMSI, GPSI, and IMEI for handles. Only the subscription tool reads the handle map, and each lookup is audited.
- The router tool forces `type` to `STATE` and strips `auth-password` and other key leaves with a deny list, the real secret control. It hashes descriptions.
- The analytics tool asks for a past period and returns one value per NF instance on the vendor's scale.
- A formatter caps each result as a short `CONTEXT n` block, so the Safety prompt fits its trained length.
- Never reaches the model: subscriber identifiers, authentication data, router secrets, and per-UE analytics.

### Model call

Step 2 repeats for each tool round.

1. **Route the question.** `decision`: `POST /v1/chat/completions`, with `temperature` 0, `max_tokens` 1, `logprobs`, `top_logprobs`, `chat_template_kwargs`, and two lettered options. It is a routing label, logged to the trace.

    ```json
    {"model": "otel-decision", "temperature": 0, "max_tokens": 1, "logprobs": true, "top_logprobs": 64,
     "chat_template_kwargs": {"enable_thinking": false},
     "messages": [
      {"role": "system", "content": "You are a typed decision engine. Reply with exactly one answer label (a single letter or number) and nothing else. Do not explain."},
      {"role": "user", "content": "State:\nQuestion from an engineer: Is the BGP session from pe-12 to 198.51.100.9 up, and is the SMF set in region east loaded?\nTools available: router_get, nwdaf_nf_load, subscription_get\n\nQuestion: Which model should answer this question?\nOptions:\nA. Small model: one or two direct reads\nB. Large model: several reads and reasoning across systems\nAnswer with the letter only."}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "length", "message": {"role": "assistant", "content": "A"},
      "logprobs": {"content": [{"token": "A", "logprob": -0.3011,
        "top_logprobs": [{"token": "A", "logprob": -0.3011}, {"token": "B", "logprob": -1.3471}]}]}}]}
    ```

    A is 0.74, over the routing threshold, so the small LLM answers.

2. **Read state.** `llm`: `POST /v1/chat/completions`, with `messages`, `tools`, and `tool_choice`.

    ```json
    {"model": "otel-llm-small", "tool_choice": "auto",
     "messages": [{"role": "system", "content": "<read-only operations skill>"},
                  {"role": "user", "content": "Is the BGP session from pe-12 to 198.51.100.9 up, and is the SMF set in region east loaded?"}],
     "tools": [{"type": "function", "function": {"name": "router_get", "description": "Read one allow-listed OpenConfig state path",
       "parameters": {"type": "object", "properties": {"device": {"type": "string"}, "path": {"type": "string"}}, "required": ["device", "path"]}}},
               {"type": "function", "function": {"name": "nwdaf_nf_load", "description": "Read NF load statistics for an NF set",
       "parameters": {"type": "object", "properties": {"nf_set": {"type": "string"}, "period": {"type": "string"}}, "required": ["nf_set"]}}}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "tool_calls", "message": {"role": "assistant", "content": null,
      "tool_calls": [{"id": "call-1", "type": "function", "function": {"name": "router_get", "arguments": "{\"device\": \"pe-12\", \"path\": \"/network-instances/network-instance[name=default]/protocols/protocol[identifier=BGP][name=BGP]/bgp/neighbors/neighbor[neighbor-address=198.51.100.9]/state\"}"}},
                     {"id": "call-2", "type": "function", "function": {"name": "nwdaf_nf_load", "arguments": "{\"nf_set\": \"smf-set-east\", \"period\": \"last-15m\"}"}}]}}]}
    ```

    ```json
    {"role": "tool", "tool_call_id": "call-1", "content": "{\"session-state\": \"ESTABLISHED\", \"last-established\": \"2026-12-04T22:10:03Z\", \"prefixes-received\": 812}"}
    ```

    ```json
    {"role": "tool", "tool_call_id": "call-2", "content": "{\"analytics\": \"NF load information\", \"nf_set\": \"smf-set-east\", \"period\": \"last-15m\", \"instances\": [{\"nfType\": \"SMF\", \"nfInstanceId\": \"smf-e1\", \"nfLoadLevelAverage\": 68}, {\"nfType\": \"SMF\", \"nfInstanceId\": \"smf-e2\", \"nfLoadLevelAverage\": 74}], \"scale\": \"vendor percent\"}"}
    ```

3. **Check the answer.** `safety`: `POST /v1/completions`, with a card-format `prompt`. Without support it returns "I do not have enough information based on the provided context to answer your question."

    ```json
    {"model": "otel-safety", "max_tokens": 128, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nIs the BGP session from pe-12 to 198.51.100.9 up, and is the SMF set in region east loaded?\n\nRetrieved Contexts\nCONTEXT 1\nrouter_get pe-12 neighbor 198.51.100.9: session-state ESTABLISHED since 2026-12-04T22:10:03Z, 812 prefixes received.\nCONTEXT 2\nnwdaf_nf_load smf-set-east, last 15 minutes: smf-e1 load 68 percent, smf-e2 load 74 percent (vendor scale).\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " The BGP session from pe-12 to 198.51.100.9 is established, and the two SMF instances in region east are at 68 and 74 percent load over the last 15 minutes.", "finish_reason": "stop"}]}
    ```

4. **Write the answer.** `llm`: the next turn returns the cited answer.

    ```json
    {"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant",
      "content": "The BGP session from pe-12 to 198.51.100.9 is ESTABLISHED, with 812 prefixes received [call-1]. Over the last 15 minutes, smf-e1 is at 68 and smf-e2 at 74 on the vendor's percent scale [call-2]."}}]}
    ```

    The comparator keeps the state and load values and drops the prefix count, which Safety did not mention.

### Output and destination

| Output | Fields | Destination |
|---|---|---|
| Answer | Values that match Safety's answer, each with its tool citation | The engineer, in the chat front end |
| Abstain | The tools called and the reason | The engineer, in the chat front end |
| Trace | Routing label probabilities, the chosen model and revision, tool results with handles, and the Safety answer | Your trace store, kept for the period the data protection officer sets |

### Safety valves

- If Decision fails or its label mass is below the floor, the large LLM answers, which is safer and costlier.
- A failed tool call makes the answer say so, with no claim drawn from it.
- If Safety abstains, the agent abstains and lists the tools it called; if Safety is down, the agent returns the formatted tool results only.
- Nothing writes: the agent holds no write or notify tool, and routers deny `Set` to the tool's user where they support gNSI.

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| MCP gateway in Red Hat Connectivity Link | Deploy | Regional or core cluster | Authorizes each tool call by role; a deny returns 403. You add an `AuthPolicy` per tool, and the subscription role follows the data protection officer's policy |
| Red Hat AI Inference (vLLM) on Red Hat OpenShift AI with KServe | Deploy | Regional | Serves Safety and the small LLM, one service each, and Decision on a vLLM version its card names. You pin each revision |
| Distributed Inference with llm-d in Red Hat OpenShift AI | Deploy | Core pool | Serves the large LLM for questions routed up. You pin the revision |
| NeMo Guardrails in Red Hat OpenShift AI | Deploy | Your choice | Screens input and tool responses. You set the rails |
| Chat front end with the identifier-to-handle step | Build | Regional or core cluster | Takes the question and keeps subscriber identifiers away from the models. Owner: platform team |
| Router MCP server with the state-path allow-list, the leaf deny list, and a `show` fallback under AAA command authorization | Build | Beside the gateway, attached to the management network | Reads router state with a read-only user. Owner: platform team |
| Analytics MCP server on the chosen path | Build | Core, inside the security domain that path needs | Reads NF load and slice load, never for a single UE. Owner: platform team |
| Subscription MCP server, handle store, and lookup audit log | Build | Core | Reads allow-listed fields by handle and records who looked up which handle. Owner: platform team |
| Context formatter and value comparator | Build | Agent runtime | Turns tool results into `CONTEXT n` blocks and compares the values in the two answers. Owner: platform team |
| Read-only tool manifests and skills | Build | Agent runtime | Set what the agent may call and how it answers. Owner: SME |
| Golden set of state questions with SME-checked answers, the routing threshold, and the Safety pass rule | Build | Your lab and the policy repository | Measure answers and decide when to use the large LLM. Owner: model owner |

## What you need

- [ ] Models: the three slots, chosen from the family in [PB-01](../../../platform/intake-model-selection/README.md), each pinned by revision with its licence chain recorded
- [ ] Platform blueprints: the pages for [PB-02](../../../platform/evaluation-acceptance/README.md), [PB-04](../../../platform/serving-routing-placement/README.md), [PB-05](../../../platform/integration/README.md), [PB-06](../../../platform/safety-autonomy-gating/README.md), [PB-08](../../../platform/security-identity-sandbox/README.md), and [PB-09](../../../platform/quality-operations/README.md)
- [ ] Read tools: gNMI Get and Subscribe on routers, NF load and slice load analytics, and subscription reads through the provisioning system or UDM, each listed in a read-only tool manifest
- [ ] Tool access: the gateway applies the deny-unless-allowed rule in [PB-05](../../../platform/integration/README.md#per-tool-authorization), and no manifest lists gNMI Set or a subscription write
- [ ] Agent identity: a workload identity bound to the read roles only, as PB-08 sets out
- [ ] Subscriber data: subscription reads stay under your data protection officer's controls, and test sets use fictitious subscribers only
- [ ] Decision engine: vLLM 0.26 or 0.30 on CUDA or ROCm, as the [Decision model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) states
- [ ] Traces: every tool call, routing label, and answer, as PB-09 sets out
- [ ] Placement: the regional site runs Decision, Safety, and the small LLM. The core runs the large LLM.

Key flags for each slot, copied from [PB-04](../../../platform/serving-routing-placement/README.md#key-flags-per-slot). Start the Safety slot with its own pinned revision and no tool-calling flags. The 31B tool-call flags wait on a smoke test, and the small LLM takes the flags its family needs.

```text
# LLM 31B (pin the revision; text-only; tool calling)
--revision <sha> --enable-auto-tool-choice --tool-call-parser gemma4 \
--limit-mm-per-prompt '{"image": 0, "audio": 0}'
# Decision (card recipe)
--revision <sha> --max-logprobs 64 --enable-prefix-caching --max-model-len 16384
```

Any component can be replaced. The Red Hat products named here show one way to build this design.

### What you bring

<!-- generated:what-you-bring start -->

| Model change | Your expertise | How far to climb |
|---|---|---|
| No model change: a skill per role and a capability manifest per tool | A golden set your experts label; gate labels from your approvers; a contract for each tool | Configure first, and train only on a measured gap, as [PB-03 Adaptation](../../../platform/adaptation/README.md) sets out |

| Item | Network component | Mechanism | Owner | Matrix row |
|---|---|---|---|---|
| gNMI Get and Subscribe read tool contracts | Transport and IP | MCP tool contract | Platform team | [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip) |
| NWDAF analytics and subscription read tools | 5G core CNFs | MCP tool contract | Platform team | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Read-only manifests for router and core tools | Transport and IP; 5G core CNFs | Skill or capability manifest | SME | [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip); [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Read-only ceilings and the routing threshold | Transport and IP; 5G core CNFs | Gate and action-layer policy | Risk owner | [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip); [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |

<!-- generated:what-you-bring end -->

### What you must add

| Gap | What you add | Source |
|---|---|---|
| Read tools | Read-only tool manifests with checked schemas for each router and core tool, because the card's tool-use training holds no telecom tool-calling examples | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#tool-use-and-instruction-following) |
| Core data | Tests on your own core analytics and subscription reads, because the card's training leaves out 5G core signalling data | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#telecommunications-data-not-included-in-training) |
| Core interfaces | Analytics and subscription clients on the paths your core security allows: an NF consumer the NWDAF vendor accepts, the NEF for slice load only, an existing store, or performance counters; subscription reads through your provisioning system or UDM | [3GPP TS 23.288](https://www.3gpp.org/DynaReport/23288.htm), [3GPP TS 29.504](https://www.3gpp.org/DynaReport/29504.htm), [3GPP TS 29.505](https://www.3gpp.org/DynaReport/29505.htm) |
| Router telemetry | gNMI Get and Subscribe access on your routers, with the Set call left out of every manifest | [gNMI specification](https://github.com/openconfig/reference/blob/master/rpc/gnmi/gnmi-specification.md) |
| Router secrets | A lab test that configures a BGP key and other secrets on each router model, reads every allow-listed path, and checks that the deny list strips them | [OpenConfig BGP common model](https://raw.githubusercontent.com/openconfig/public/master/release/models/bgp/openconfig-bgp-common.yang) |
| Subscription fields | The list of subscription fields engineers may see through the agent, signed off by your data protection officer | [3GPP TS 29.505](https://www.3gpp.org/DynaReport/29505.htm) |
| Language scope | Tests in every language your engineers ask in, because the card's quality claims cover English text only | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#supported-language-and-modality) |

## Governance

Every outcome is LOOK. The ceiling is inform, and nothing reaches the [decision gate](../../../architecture/decision-gate.md), because the agent holds read tools only.

| Action | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|
| Read router state, analytics, or subscription data through a read tool | LOOK | None: the gateway allows read roles only | Recorded by your legal team in the classification record |
| Answer a state question, citing the tool output | LOOK | None: the engineer reads the answer and its sources | Recorded by your legal team in the classification record |
| Abstain and list the tools called | LOOK | None: the engineer sees what was checked | Recorded by your legal team in the classification record |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| Decision routing threshold | The label probability over which the large LLM answers instead of the small LLM | Model owner | Run the small and large LLM on the same golden set, and keep a band on the small LLM only while it stays within the non-inferiority margin |
| Non-inferiority margin | The largest drop against the incumbent that still counts as no worse | Risk owner | Run candidate and incumbent on identical items and set the margin from the run-to-run noise |
| LLM groundedness floor | The lowest share of answers whose claims the tool output supports | Risk owner, with subject-matter expert (SME) review | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md): score a golden set of state questions with SME-checked answers |
| Safety abstain-recall floor | The lowest share of insufficient-context items where the Safety slot abstains | Risk owner, with SME review | Remove the tool output from items and measure correct abstention |
| Tool error rate threshold | The share of failed tool calls that raises an alert | Platform team | Read the tool error rate from the trace over a shadow window |
| Trace live retention period | How long traces that hold subscription reads stay in live storage | Data protection officer | Set it from your data protection rules for subscriber data |

This page gives no default values. Each owner sets the value with SME review and versions it with the policy that `policy_version` names.

## Sources

Each key claim links its source, as set out in [the Sources table](../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | The tool-use training holds general examples only, with no telecom tool-calling or MCP examples, and agentic use needs an external tool runtime with checked tool schemas | model card | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#tool-use-and-instruction-following) |
| 2 | The 31B training leaves out 5G core control-plane and inter-NF signalling data | model card | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#telecommunications-data-not-included-in-training) |
| 3 | The 31B targets English-language use, and all its quality claims are text-only | model card | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#supported-language-and-modality) |
| 4 | Use the Decision model's label probabilities for confidence thresholds and routing; serve it on vLLM 0.26 or 0.30 | model card | [OTel-2.0-Decision-26B-A4B-4bit model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) |
| 5 | TS 23.288 sets out the 5G System architecture for network data analytics services | project documentation | [3GPP TS 23.288](https://www.3gpp.org/DynaReport/23288.htm) |
| 6 | TS 29.504 specifies the Unified Data Repository services, and TS 29.505 their use for subscription data | project documentation | [3GPP TS 29.504](https://www.3gpp.org/DynaReport/29504.htm), [3GPP TS 29.505](https://www.3gpp.org/DynaReport/29505.htm) |
| 7 | gNMI is a gRPC protocol for reading and changing device configuration and for streaming telemetry; `Get` suits small objects, and a `Get` with no `type` returns config, state, and operational data | project documentation | [gNMI specification](https://github.com/openconfig/reference/blob/master/rpc/gnmi/gnmi-specification.md) |
| 8 | The OpenConfig BGP neighbour model holds `auth-password`, an MD5 authentication password, in a grouping the state container repeats | project documentation | [OpenConfig BGP common model](https://raw.githubusercontent.com/openconfig/public/master/release/models/bgp/openconfig-bgp-common.yang) |
| 9 | gNSI authorization sets which user can call which RPC, such as `Set`, but does not filter data paths | project documentation | [gNSI authorization policy](https://github.com/openconfig/gnsi/blob/main/authz/README.md) |
| 10 | The NWDAF analytics API reads `GET /analytics` with an `event-id` such as `NF_LOAD`, and declares OAuth 2.0 tokens from the NRF | project documentation | [Nnwdaf_AnalyticsInfo API](https://forge.3gpp.org/rep/all/5G_APIs/-/raw/REL-19/TS29520_Nnwdaf_AnalyticsInfo.yaml) |
| 11 | The UDR stores subscription data for the UDM, and its service interface serves network function consumers such as UDM, PCF, and NEF | project documentation | [3GPP TS 23.501](https://www.etsi.org/deliver/etsi_ts/123500_123599/123501/19.06.00_60/ts_123501v190600p.pdf) |
| 12 | The Safety model answers from the retrieved context or returns a fixed abstain sentence, within a 1500-token training length | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| 13 | MCP clients should log tool usage for audit purposes | project documentation | [MCP tools specification](https://modelcontextprotocol.io/specification/2025-06-18/server/tools) |

## Deploy and verify

Apply these steps in order; nothing goes live before the lab tests pass.

1. Pin the large LLM, Decision, and Safety, and choose the small LLM through intake ([PB-01](../../../platform/intake-model-selection/README.md)), recording each revision.
2. Deploy the slots with the flags in What you need, and run a tool-call smoke test on the golden set for each LLM.
3. Build the read tools on the paths your core security allows, with the state-path allow-list, the leaf deny list, and the signed-off subscription field list.
4. Run the lab tests: a router read with a configured BGP key never shows the key, `Set` is denied, and a denied `show` command fails.
5. Score both LLMs on the golden set, set the routing threshold, and run in shadow beside engineers.

| Check | PB-02 gate or parameter |
|---|---|
| Answers rest on what the tools returned | LLM groundedness floor |
| Safety abstains when the tool output is removed | Safety abstain-recall floor |
| The small LLM stays no worse than the large LLM on the questions routed to it | Decision routing threshold |
| A router read with a configured BGP key never returns the key | Router tool lab test |
| Failed tool calls stay below the alert level | Tool error rate threshold |

- Agent-school: 101 and 401, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)

## Limitations

- It never changes a router or a core function.
- A tool with stale data gives a stale answer.
- Subscription reads carry subscriber data, so your data protection officer sets who may read what.
- NF load needs a path your NWDAF vendor or performance store supports; the NEF path gives slice load only.
- The card's tool-use training has no telecom examples, so test each tool first.
- The quality claims cover English only, so other languages need their own evaluation.
