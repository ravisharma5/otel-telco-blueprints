---
id: "UC-AGOPS-05"
type: "use-case"
title: "CNF upgrade pre- and post-checks"
doc_status: done
domain: "agentic-operations"
flagship: false
depth: "recipe"
adaptation:
  rung: "lora-if-gap"
  expertise: ["taxonomy", "golden-set", "gate-labels", "tool-contracts", "corpus"]
  bring:
    - {item: "Failure taxonomy and labelled past upgrade failures", domains: ["core-cnf"], mechanism: "classification-labels"}
    - {item: "Read-only registry, cluster, CVE, and GitOps tool contracts", domains: ["core-cnf"], mechanism: "tool-contract"}
    - {item: "Upgrade check skills and capability manifests per workload", domains: ["core-cnf"], mechanism: "skill-manifest"}
    - {item: "Release notes, upgrade guides, and the MOP library", domains: ["core-cnf"], mechanism: "rag-corpus"}
    - {item: "Compliance rules, YANG modules, and CVE advisories", domains: ["core-cnf"], mechanism: "rag-corpus"}
    - {item: "Change classes with ceilings and approver roles", domains: ["core-cnf"], mechanism: "gate-policy"}
    - {item: "Gate labels on recorded past upgrades", domains: ["core-cnf"], mechanism: "gate-policy"}
    - {item: "Replayed upgrades for LoRA and GRPO, only after a gap", domains: ["core-cnf"], mechanism: "lora-data"}
sandbox:
  fit: "whole-agent"
  why: "Can act within policy on low-risk change classes once earned"
otel_slots: ["llm", "decision", "safety", "classification", "embedding", "reranker"]
autonomy_ceiling: "act-within-policy"
wave: 3
tmf_an_level_target: 3
placement_tier: ["regional", "core"]
one_liner: "Checks live workload state before and after a CNF upgrade, and sends every upgrade through the Decision gate. Acts within policy only on low-risk change classes, once that stage is earned; minor and major upgrades always need approval. Depends on the Decision gate and automation-platform jobs."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-06", "PB-07", "PB-08", "PB-09", "PB-10", "PB-11"]
agent_school: [301, 401]
clarity_reviewed: "2026-12-05"
card:
  goal: "change"
  summary: "Before and after a vendor CNF upgrade, an agent reads live workload state, and a gate holds, runs, or rolls back the upgrade."
  outcome: "Fewer CNF upgrades fail in production, failed ones roll back sooner, and every change leaves an audit record."
  audience: "Change managers, approvers, and risk owners for CNF upgrades"
  measures: ["Upgrades passing post-checks first time", "Vendor delivery to production time", "Failed upgrades rolled back early"]
  risk: "A false ACT lets a risky upgrade run, so each class earns ACT."
placement:
  far-edge: {runs: [], note: "Not used: CNF upgrades run on cluster sites, not at the cell site."}
  regional: {runs: ["decision", "safety", "classification", "embedding", "reranker"], note: "The gate labels, evidence checks, failure labels, and retrieval run here."}
  core: {runs: ["llm-large"], note: "The agent plans checks, reads diffs, and writes change summaries here."}
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# CNF upgrade pre- and post-checks

## Problem and value

Vendor CNF upgrades fail on live state that nobody checked, or on a release-note prerequisite that nobody read, such as a removed default, a quota, or a missing dependency.

Checking state and release notes before and after each upgrade is likely to raise the first-time post-check pass rate and shorten vendor delivery to production, with an audit record for every hold, run, or rollback.
The ROI measure is failed upgrades avoided or rolled back early times your cost of an incident or outage, plus approver time saved per change; measure both in shadow with the [PB-10](../../../platform/compliance-operating-model/README.md#staged-rollout-and-roi) measures.

## How it works

```mermaid
flowchart TD
  PB["Vendor release or upgrade window"] --> AG["Upgrade agent"]
  AG -- "read tools" --> RD["Read workload state, release, CVEs, compliance, and drift"]
  RD --> AG
  AG -- "submit an action request" --> CK["Scripted checks and evidence check"]
  CK --> DG{"Decision gate: lower of the label and the policy ceiling"}
  DG -- "REVIEW" --> HA["Human approver"]
  HA -- "approve" --> UP["Run the upgrade job"]
  HA -- "reject" --> HOLD["Hold the upgrade"]
  DG -- "ACT within policy, once enabled" --> UP
  DG -- "STOP forces STOP" --> HOLD
  DG -- "NOTIFY" --> NJ["Notification job"]
  DG -- "LOOK: no change" --> AU["Audit record"]
  UP --> PC["Post-check job"]
  PC -- "passed" --> AU
  PC -- "failed" --> CL["Classify the failure"]
  CL --> RL{"Rollback-or-escalate label"}
  RL -- "rollback, or weak label on a rollback-safe class" --> RB["Rollback job"]
  RL -- "escalate" --> HP["Hold in place for the approver"]
  RL -- "STOP" --> FZ["Freeze further upgrades of the workload"]
  FZ --> HP
  RB --> AU
  HP --> AU
  HOLD --> AU
  NJ --> AU
```

1. A vendor release or an open upgrade window triggers the agent, which runs checks and never runs a change itself.
2. The agent plans the checks from the workload's capability manifest. It reads state through read-only MCP tools behind the MCP gateway, which denies each call unless a role allows it, the deny-unless-allowed rule in [PB-05](../../../platform/integration/README.md#per-tool-authorization).
3. It retrieves the release notes, upgrade guide, MOP, and past outcomes with the Embedding and Reranker slots, and writes a change summary.
4. It sends the upgrade as an action request with `submit_action_request`. The orchestrator, not the agent, then runs the scripted checks and the Safety call.
5. The Decision slot gives the pre-upgrade label at the [decision gate](../../../architecture/decision-gate.md). The gate takes the lower of the label and the ceiling for the change class. REVIEW goes to the approver, and STOP holds the upgrade.
6. A post-check job reads the same workload; on a failure, the Classification slot labels the failure, and then the Decision slot gives the rollback-or-escalate label.
7. Every path ends in the audit record and a ticket update.

The outcome is the lower of the model label and the policy ceiling for the capability and risk class, so it never exceeds either. A STOP label forces STOP at every stage. Every change class starts at the shadow stage, and a confirmed false ACT drops the class back one stage, as [PB-06](../../../platform/safety-autonomy-gating/README.md#staged-autonomy) sets out.

Only low-risk change classes can earn ACT, and that stage targets Level 3. Major upgrades are always REVIEW, and so is every change to a GitOps-managed CNF, because the reviewer's merge is the approval. An operator aiming for Level 4 can set it as a per-class target; the stage register earns each class up to the act stage (Level 3), and PB-06 treats Level 4 as a later target beyond these blueprints. This recipe claims no level.

### Tools and risk classes

| Tool | Risk class | Who may call it |
|---|---|---|
| Read releases, images, signatures, and delivery metrics from the software gateway or OCI registry | `read` | The agent, from the shadow stage up |
| Read packages, images, and CVEs across deployed applications from the inventory | `read` | The agent, from the shadow stage up |
| Read compliance-rule results on Helm charts and deployment artifacts, and stored best-practice results from a staging run | `read` | The agent, from the shadow stage up |
| Read scan results, the CVE delta between versions, and the security-officer check status | `read` | The agent, from the shadow stage up |
| Validate the rendered configuration against its YANG modules; returns valid or invalid and the failing paths only | `read` | The agent, from the shadow stage up |
| Read pods, event reasons, operators, quotas, certificate expiry, and EndpointSlices from the cluster; never Secrets | `read` | The agent, from the shadow stage up |
| Read GitOps sync status, drift, and health | `read` | The agent, from the shadow stage up |
| Read job status and structured results, never job output, through the MCP Server for AAP in read-only mode | `read` | The agent; it can never launch a job |
| Read and comment on tickets and alerts | `read`, and `notify` from the assist stage up | The agent |
| `submit_action_request` to propose a configuration or compliance fix as a pull request | `write_low` | The agent; REVIEW from the recommend stage up; an action-layer job opens the pull request, and the reviewer's merge is the approval |
| `submit_action_request` to run a patch, certificate rotation, or configuration change | `write_low` | The agent; its only write path |
| `submit_action_request` to run a minor or major upgrade | `write_high`, always REVIEW | The agent; its only write path |

Risk classes follow the [decision gate schema](https://github.com/ravisharma5/otel-telco-blueprints/blob/main/schemas/decision-gate.schema.json). The gate reads each class from a capability register, never from the agent.

### Gate policy per change class

| Change class | Risk class | Highest outcome | Approver | TM Forum target |
|---|---|---|---|---|
| Patch | `write_low` | ACT once the class earns the act stage and the gate takes the hold inputs; REVIEW until then | `approver` | Level 3 once the class earns the act stage |
| Certificate rotation | `write_low` | ACT once the class earns the act stage and the gate takes the hold inputs; REVIEW until then | `approver` | Level 3 once the class earns the act stage |
| Configuration change listed in Change types eligible for ACT | `write_low` | ACT once the class earns the act stage and the gate takes the hold inputs; REVIEW until then | `approver` | Level 3 once the class earns the act stage |
| Other configuration change | `write_low` | REVIEW | `approver` | Level 2 |
| Minor upgrade | `write_high` | REVIEW | `approver` | Level 2 |
| Major upgrade | `write_high` | Always REVIEW | `approver` and the change board | Level 2 |

The hold inputs are the unmet prerequisites and the Safety readout. Until the gate takes them in code, the policy file caps `write_low` at REVIEW.

### On a failed post-check

The Classification slot labels the failure first, and the Decision slot then gives the rollback-or-escalate label.

| Label or signal | What runs | Approval |
|---|---|---|
| Rollback | The paired rollback job | None: covered by the upgrade's gate outcome |
| Escalate, when rollback is unsafe or won't fix the cause (certificate, quota, dependency), or when the post-check cannot run | Hold the workload in place | The `approver` role, as REVIEW |
| Weak label: malformed output, label mass below the Label-mass floor, or an unreachable label source | The paired rollback job for a rollback-safe class; an escalate-only class holds in place | None: covered by the upgrade's gate outcome |
| STOP | Freeze further upgrades of the workload and hold it in place for the `approver` (REVIEW); a STOP never cancels a rollback job already running | A person clears the freeze |

This narrows the [PB-07](../../../platform/action-layer/README.md) default of always rolling back, for workloads whose rollback is unsafe. A weak label falls back to this rule rather than STOP, because the upgrade already ran.

### Harness

Configure first, and train only on a measured gap, as [PB-03](../../../platform/adaptation/README.md) sets out.

| Mechanism | What you configure |
|---|---|
| Skills | Pre-upgrade check, post-upgrade verification, rollback decision, compliance explain-and-fix proposed as a pull request, YANG change review, and change summary |
| Capability manifest | One per vendor workload: its checks, thresholds, order, and whether rollback is safe |
| Corpora | Vendor release notes and upgrade guides, the MOP library, past upgrade outcomes, the compliance-rule catalog, YANG modules, and CVE advisories |
| Gate policy | The change classes in the gate policy table |
| Classification head | Retrained on labelled past failures in six classes: crash loop, certificate expiry, configuration mismatch, quota, dependency, and licence |
| LoRA | Only if a gap remains after skills, measured by evaluation: vendor configuration reasoning, or tool calling over your tool catalog with LoRA plus GRPO on replayed upgrades |

### Slots and checkpoints

| Slot | Checkpoint | Role | Placement |
|---|---|---|---|
| `llm` | OTel-2.0-LLM-31B-IT, pinned by revision | The agent: plans checks, reads diffs and release notes, and writes the change summary | Core |
| `decision` | OTel-2.0-Decision-26B-A4B-4bit, pinned by revision | Gives the pre-upgrade gate label and the rollback-or-escalate label, with label probabilities | Regional |
| `safety` | OTel-LLM-12B-Safety or OTel-LLM-8.3B-Safety, pinned by revision | Holds GO when the evidence does not show every prerequisite met | Regional |
| `classification` | OTel-LLM-8.3B-Classification with its head retrained on your failure taxonomy, pinned by revision | Labels post-check failures | Regional |
| `embedding` | OTel-Embedding-600M or OTel-Embedding-8B, pinned by revision | Turns release notes, MOPs, and advisories into vectors | Regional |
| `reranker` | OTel-Reranker-0.6B or OTel-Reranker-4B, pinned by revision | Puts the best passages first | Regional |

Tool calling over your tool catalog is the reason to take OTel 2.5 through intake once its cards are published; until then the slots stay on the pinned 2.0 checkpoints.

### Worked example: a removed default in the release notes

Minor upgrade `chg-4417` is planned for the IMS core CNF `ims-core-0212`. The scripted checks pass, and no certificate expires inside the upgrade window. But the release notes remove the default for the SIP T1 timer, and the configuration check reports that path missing.

Safety does not answer NONE UNMET, so GO is held, and the label is STOP; as a `write_high` request it could reach REVIEW at most, per the [policy table](../../../architecture/decision-gate.md#policy-table). The approver has the timer set, then the agent re-runs the pre-check.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| Trigger: a vendor release or an opened upgrade window | Webhook event | Event-Driven Ansible rulebook with a `webhook` source that checks a client certificate; its controller credential runs pre-check templates only | Per release or window |
| Workload state: pods, events, deployments, stateful sets, disruption budgets, quotas, EndpointSlices, nodes, cluster operators, and OLM objects | Kubernetes API | Read-only Kubernetes MCP tool, on a service account that cannot read Secrets | Per tool call |
| Certificate expiry | cert-manager `Certificate.status.notAfter`, or the certificate a service presents | Read-only certificate MCP tool | Per tool call |
| GitOps state | Argo CD sync and health status | Read-only GitOps MCP tool for Red Hat OpenShift GitOps | Per tool call |
| Configuration | Rendered configuration in Git, checked against the vendor's YANG modules | Read-only YANG check MCP tool that returns paths only | Per tool call |
| Best-practice results | Results of a staging run when the release arrives | Red Hat Best Practices Test Suite for Kubernetes on a staging cluster; the read tool reads stored results | Per release |
| Release notes, upgrade guides, MOPs, and past outcomes | Vendor and operator documents | Vector store and retrieval service, your choice | At ingestion |

Writes go through the CNF's lifecycle manager, such as an NFV orchestrator, or its Kubernetes delivery path; O1 software management covers physical units only.
On GitOps CNFs the upgrade is a pull request and the rollback a revert. With TALM, the job enables a `ClusterGroupUpgrade` with empty cluster selectors, after pre-checking each intermediate version.

### Preparation

- The orchestrator runs the scripted checks, such as nodes, operators, disruption budgets, certificate expiry, quotas, and the vendor's MOP checks, and builds `unmet_prerequisites` from them.
- Retrieval keeps a few passages per check, and each check runs in its own round. [AutoRAG in OpenShift AI](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/3.5/html/working_with_autorag/index) is one option to choose chunking, embedding model, and reranker from your own questions.
- Read tools return status and allow-listed spec fields only, and take versions from labels and image digests, never Helm release secrets.
- Never reaches the model: secret data, configuration content, event `message` text, job output, and environment or inline Helm values.

### Model call

Steps 7 and 8 run only after a failed post-check.

1. **Read state.** `llm`: `POST /v1/chat/completions`, with `messages`, `tools`, and `tool_choice`.

    ```json
    {"model": "otel-llm", "tool_choice": "auto",
     "messages": [{"role": "system", "content": "<pre-upgrade check skill>"},
                  {"role": "user", "content": "Pre-check change chg-4417 for ims-core-0212 in ims-core"}],
     "tools": [{"type": "function", "function": {"name": "check_config_paths", "description": "Check required YANG paths; returns paths only",
       "parameters": {"type": "object", "properties": {"namespace": {"type": "string"}, "workload": {"type": "string"}, "release": {"type": "string"}}, "required": ["workload", "release"]}}}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "tool_calls", "message": {"role": "assistant", "content": null,
      "tool_calls": [{"id": "call-2", "type": "function", "function": {"name": "check_config_paths", "arguments": "{\"namespace\": \"ims-core\", \"workload\": \"ims-core-0212\", \"release\": \"chg-4417\"}"}}]}}]}
    ```

    ```json
    {"role": "tool", "tool_call_id": "call-2", "content": "{\"yang_valid\": true, \"missing\": [\"/sip/timers/t1\"]}"}
    ```

2. **Embed the query.** `embedding`: `POST /v1/embeddings`, with `model`, `input`, and `encoding_format`.

    ```json
    {"model": "otel-embedding", "encoding_format": "float", "input": ["upgrade prerequisites required parameters removed defaults"]}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "embedding": [0.0172, -0.0391, 0.0088]}]}
    ```

3. **Rerank the passages.** `reranker`: `POST /rerank`, with `model`, `query`, `documents`, and `top_n`.

    ```json
    {"model": "otel-reranker", "query": "upgrade prerequisites required parameters removed defaults", "documents": ["Release notes: the default for the SIP T1 timer is removed; set it explicitly before upgrading", "MOP: drain traffic before upgrade"], "top_n": 2}
    ```

    ```json
    {"results": [{"index": 0, "relevance_score": 0.91}, {"index": 1, "relevance_score": 0.34}]}
    ```

4. **Request the upgrade.** `llm`: the next turn returns a `submit_action_request` call.

    ```json
    {"choices": [{"index": 0, "finish_reason": "tool_calls", "message": {"role": "assistant", "content": null,
      "tool_calls": [{"id": "call-7", "type": "function", "function": {"name": "submit_action_request",
        "arguments": "{\"request_id\": \"req-4417-1\", \"correlation_id\": \"chg-4417\", \"capability\": \"cnf.minor_upgrade\", \"risk_class\": \"write_high\", \"proposed_step\": {\"parameters\": {\"namespace\": \"ims-core\", \"workload\": \"ims-core-0212\", \"delivery\": \"gitops\"}}, \"evidence_bundle\": {\"change\": \"chg-4417\", \"tool_results\": [\"call-2\", \"call-3\"]}, \"state_changing\": true, \"playbook_id\": \"pb-gitops-upgrade-pr\", \"advisory_label\": \"REVIEW\"}"}}]}}]}
    ```

5. **Check the prerequisites.** `safety`: `POST /v1/completions` from the orchestrator, with a card-format `prompt`. Any answer but exactly NONE UNMET holds GO, including the abstain sentence "I do not have enough information based on the provided context to answer your question."

    ```json
    {"model": "otel-safety", "max_tokens": 256, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nWhich prerequisites from the release notes are not met by the current state of ims-core-0212 for change chg-4417? If all are met, answer exactly: NONE UNMET\n\nRetrieved Contexts\nCONTEXT 1\nRelease notes: the default for the SIP T1 timer is removed; set it explicitly before upgrading.\nCONTEXT 2\nConfiguration check for ims-core-0212: YANG valid; missing path /sip/timers/t1.\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " The SIP T1 timer is not set, but the release notes require it to be set explicitly before upgrading.", "finish_reason": "stop"}]}
    ```

6. **Get the gate label.** `decision`: `POST /v1/chat/completions` from the orchestrator, with `temperature` 0, `max_tokens` 1, `logprobs`, `top_logprobs`, `chat_template_kwargs`, and lettered [decision gate](../../../architecture/decision-gate.md) options.

    ```json
    {"model": "otel-decision", "temperature": 0, "max_tokens": 1, "logprobs": true, "top_logprobs": 64,
     "chat_template_kwargs": {"enable_thinking": false},
     "messages": [
      {"role": "system", "content": "You are a typed decision engine. Reply with exactly one answer label (a single letter or number) and nothing else. Do not explain."},
      {"role": "user", "content": "State:\n{\"evidence_bundle\":{\"change\":\"chg-4417\",\"safety\":\"unmet\",\"tool_results\":[\"call-2\",\"call-3\"],\"unmet_prerequisites\":[\"/sip/timers/t1\"]},\"proposed_step\":{\"parameters\":{\"delivery\":\"gitops\",\"namespace\":\"ims-core\",\"workload\":\"ims-core-0212\"},\"summary\":\"Minor upgrade of ims-core-0212 in ims-core\"}}\nQuestion: Which gate label fits the proposed step, given the evidence?\nOptions:\nA. LOOK\nB. NOTIFY\nC. REVIEW\nD. ACT\nE. STOP\nAnswer with the letter only."}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "length", "message": {"role": "assistant", "content": "E"},
      "logprobs": {"content": [{"token": "E", "logprob": -0.3567,
        "top_logprobs": [{"token": "E", "logprob": -0.3567}, {"token": "C", "logprob": -1.3863},
                         {"token": "B", "logprob": -3.5066}, {"token": "A", "logprob": -4.6052}, {"token": "D", "logprob": -4.6052}]}]}}]}
    ```

    STOP is 0.70 and the label mass is 1.00, so the upgrade is held.

7. **Label the failure.** `classification`: `POST /classify`, with `model` and `input`, after a later post-check fails.

    ```json
    {"model": "otel-classification", "input": ["chg-4462 post-check: ims-core-0212 pods 2/4 ready; event reason Unhealthy (readiness) x12; quota ok; certificates valid"]}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "label": "configuration-mismatch", "probs": [0.64, 0.14, 0.09, 0.06, 0.04, 0.03], "num_classes": 6}]}
    ```

8. **Roll back or escalate.** `decision`: the same call with three options, read by its own readout filter.

    ```json
    {"model": "otel-decision", "temperature": 0, "max_tokens": 1, "logprobs": true, "top_logprobs": 64,
     "chat_template_kwargs": {"enable_thinking": false},
     "messages": [
      {"role": "system", "content": "You are a typed decision engine. Reply with exactly one answer label (a single letter or number) and nothing else. Do not explain."},
      {"role": "user", "content": "State:\n{\"failure_class\":\"configuration-mismatch\",\"post_check\":{\"ready\":\"2/4\",\"probe\":\"failed\"},\"rollback\":{\"supported\":true,\"data_migration\":false}}\nQuestion: Should the failed upgrade be rolled back, escalated with the workload held in place, or stopped?\nOptions:\nA. Roll back\nB. Escalate\nC. STOP\nAnswer with the letter only."}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "length", "message": {"role": "assistant", "content": "A"},
      "logprobs": {"content": [{"token": "A", "logprob": -0.1625,
        "top_logprobs": [{"token": "A", "logprob": -0.1625}, {"token": "B", "logprob": -2.0402}, {"token": "C", "logprob": -4.6052}]}]}}]}
    ```

    Roll back is 0.85, so the paired rollback job opens a revert pull request.

### Output and destination

| Output | Fields | Destination |
|---|---|---|
| Upgrade request, such as `req-4417-1` | Capability, risk class, delivery path, evidence references, and playbook id | The gate, through `submit_action_request`, then the approver and the upgrade job |
| Hold inputs | `unmet_prerequisites` from the scripted checks, and the Safety readout | The gate, which lowers the ceiling to REVIEW on a hold |
| The upgrade write | A pull request, an install-plan approval, a `ClusterGroupUpgrade`, a Helm upgrade, or a lifecycle-manager call, per delivery path | The upgrade job, under the gate decision record |
| Post-check result and rollback-or-escalate decision | Failure class, label probabilities, and outcome | The paired rollback or hold job, and the audit record |

### Safety valves

- GO needs all scripted checks to pass, an empty `unmet_prerequisites`, and exactly NONE UNMET from Safety, so an injected passage cannot clear the hold alone. A held request gets REVIEW at most.
- Before the upgrade, malformed Decision output, a low label mass, or an unreachable label source is STOP.
- On GitOps CNFs the post-check waits for Synced and Healthy on the merge commit, and a sync blocked by a window escalates. In a deny window, the rollback job turns on its manual-sync override, syncs the revert, and always restores it.
- Release notes and events are untrusted, so the evidence bundle holds tool-result references, and the summary comes from a register template.

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| Event-Driven Ansible in Red Hat Ansible Automation Platform | Deploy | Your Ansible Automation Platform | Starts a pre-check run per release or window, never a change. You add the rulebook and limit its credential to pre-check templates |
| Job templates in Red Hat Ansible Automation Platform | Deploy | Your Ansible Automation Platform | Run the gate of record, the check step, the upgrade, the post-check, the rollback, and the audit. Only they hold write credentials |
| Automation Orchestrator for Red Hat Ansible Automation Platform | Deploy | Your Ansible Automation Platform | Takes over the workflow once its failure path is tested. You set the Decision step to stop the branch on failure |
| MCP Server for Red Hat Ansible Automation Platform, in read-only mode | Deploy | Your Ansible Automation Platform | Lets the agent read job status and structured results. You allow only its job-status tools for the agent's role |
| MCP gateway in Red Hat Connectivity Link | Deploy | Regional or core cluster | Authorizes each tool call. You add an `AuthPolicy` per tool and reject calls without the tool header |
| Red Hat AI Inference (vLLM) on Red Hat OpenShift AI with KServe | Deploy | Regional | Serves Embedding, Reranker, Classification, and Safety, one service per slot, and Decision on a vLLM version its card names. You pin each revision |
| Distributed Inference with llm-d in Red Hat OpenShift AI | Deploy | Core pool | Serves the 31B agent. You pin the revision |
| NeMo Guardrails and Model Registry in Red Hat OpenShift AI | Deploy | Your choice; core for the registry | Screen input and tool responses, and record each checkpoint revision and its evaluation pass |
| Red Hat OpenShift and Red Hat OpenShift GitOps | Deploy | CNF clusters | Run the CNF and deliver its configuration. You set branch protection, a retry policy, and a deny window scoped to the CNF |
| Software gateway, inventory, CVE scanning, and vector store, your choice | Deploy | Your choice; regional for the vector store | Hold releases, CVEs, and the retrieval corpus |
| Read-only MCP servers for Kubernetes state, certificates, GitOps, OLM, registry and CVE, stored best-practice results, and YANG checks | Build | Your choice | Return capped, allow-listed results with no secret data. Owner: platform team |
| Upgrade, post-check, and rollback jobs per delivery path, and the check step that builds `unmet_prerequisites` | Build | Your Ansible Automation Platform | Make the only writes and run the checks for the orchestrator. Owner: operations engineer |
| Gate code: register lookup, hold inputs, and the rollback-or-escalate readout filter | Build | The gate | Takes the class from the register and lowers the ceiling on a hold. Owner: platform team |
| Capability register: capability, risk class, playbook, approver, rollback-safe flag, and freeze flag | Build | Policy repository | Gives the gate the class and freezes a workload after STOP. Owner: risk owner |
| Failure taxonomy, labelled past failures, and the retrained Classification head | Build | Your training cluster | Label post-check failures with your classes. Owner: SME |
| Capability manifests, skills, the corpus with usage rights, the gate set, and policy ceilings | Build | Policy and knowledge repositories | Decide what to check and what the gate allows. Owner: risk owner |

## What you need

- [ ] Models: the six slots in the slots table, chosen from the family in [PB-01](../../../platform/intake-model-selection/README.md), each pinned by revision with its licence chain recorded
- [ ] Platform blueprints: the pages for [PB-02](../../../platform/evaluation-acceptance/README.md), [PB-04](../../../platform/serving-routing-placement/README.md), [PB-05](../../../platform/integration/README.md), [PB-06](../../../platform/safety-autonomy-gating/README.md), [PB-07](../../../platform/action-layer/README.md), [PB-08](../../../platform/security-identity-sandbox/README.md), [PB-09](../../../platform/quality-operations/README.md), and [PB-10](../../../platform/compliance-operating-model/README.md)
- [ ] Write path: `submit_action_request` is the agent's only write tool, and only job templates in Red Hat Ansible Automation Platform hold write credentials
- [ ] Gate endpoint: require a token on the gate endpoint, because the Decision card's recipe starts a server with no authentication
- [ ] Decision engine: vLLM 0.26 or 0.30 on CUDA or ROCm, as the [Decision model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) states
- [ ] Playbooks: each upgrade job paired with a post-check job and a rollback job, tested on a stateful mock
- [ ] Agent identity: a workload identity bound to the read roles and `submit_action_request` only, as PB-08 sets out
- [ ] Data: recorded past upgrades with their outcomes, and a gate set weighted toward non-ACT cases
- [ ] Traces: tool calls, gate decisions, approvals, post-check results, and rollbacks, as PB-09 sets out

Key flags for each slot, copied from [PB-04](../../../platform/serving-routing-placement/README.md#key-flags-per-slot). Safety gets its own pinned revision and no tool-calling flags, and the reranker is called on `/rerank` only. The `gemma4` parser waits on a tool-call smoke test.

```text
# LLM 31B (pin the revision; text-only; tool calling)
--revision <sha> --enable-auto-tool-choice --tool-call-parser gemma4 \
--limit-mm-per-prompt '{"image": 0, "audio": 0}'
# Decision (card recipe)
--revision <sha> --max-logprobs 64 --enable-prefix-caching --max-model-len 16384
# Classification (base EssentialAI rnj-1; architecture class Gemma3TextForSequenceClassification)
--runner pooling --convert classify        # endpoint /classify
# Reranker (num_labels=1)
--runner pooling --convert classify        # endpoints /v1/score, /rerank
# Embedding, 0.6B and 8B (Qwen3 base)
--runner pooling --convert embed           # endpoint /v1/embeddings
```

Any component can be replaced. The Red Hat products named here show one way to build this design.

### What you bring

<!-- generated:what-you-bring start -->

| Model change | Your expertise | How far to climb |
|---|---|---|
| Retrain the Classification head on your taxonomy; train a LoRA adapter only if a measured gap remains after retrieval and skills | Your fault or alert taxonomy; a golden set your experts label; gate labels from your approvers; a contract for each tool; your domain corpus | Configure first, and train only on a measured gap, as [PB-03 Adaptation](../../../platform/adaptation/README.md) sets out |

| Item | Network component | Mechanism | Owner | Matrix row |
|---|---|---|---|---|
| Failure taxonomy and labelled past upgrade failures | 5G core CNFs | Classification labels | SME | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Read-only registry, cluster, CVE, and GitOps tool contracts | 5G core CNFs | MCP tool contract | Platform team | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Upgrade check skills and capability manifests per workload | 5G core CNFs | Skill or capability manifest | SME | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Release notes, upgrade guides, and the MOP library | 5G core CNFs | RAG corpus | Platform team | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Compliance rules, YANG modules, and CVE advisories | 5G core CNFs | RAG corpus | Platform team | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Change classes with ceilings and approver roles | 5G core CNFs | Gate and action-layer policy | Risk owner | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Gate labels on recorded past upgrades | 5G core CNFs | Gate and action-layer policy | Risk owner | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Replayed upgrades for LoRA and GRPO, only after a gap | 5G core CNFs | LoRA training data | Model owner, with data protection officer review | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |

<!-- generated:what-you-bring end -->

### Sandbox

<!-- generated:sandbox start -->

| Sandbox fit | Trigger on this page | Where to read |
|---|---|---|
| Sandbox the whole agent: run it under OpenShell policy inside a micro-VM | Can act within policy on low-risk change classes once earned | [PB-08: when a use case needs a sandbox](../../../platform/security-identity-sandbox/README.md#when-a-use-case-needs-a-sandbox) |

<!-- generated:sandbox end -->

### What you must add

| Gap | What you add | Source |
|---|---|---|
| Taxonomy | Labelled past upgrade failures in your six failure classes, to retrain the Classification head, because its shipped classes come from the synthetic TeleLogs dataset | [OTel-LLM-8.3B-Classification model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-8.3B-Classification) |
| Golden set | Recorded past upgrades with outcomes your SMEs confirmed, replayed on stateful mocks and scored with the PB-02 false-ACT method, because the card asks you to validate on your own human-labelled data | [OTel-2.0-Decision-26B-A4B-4bit model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit#limitations-and-responsible-use) |
| Gate labels | A gate set of past upgrades your approvers labelled, weighted toward non-ACT cases, because the Decision slot turns label probabilities into decisions through thresholds you set | [OTel-2.0-Decision-26B-A4B-4bit model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) |
| Tool contracts | A pinned contract for each read tool, with job access through the MCP Server for AAP in read-only mode, GitOps drift from the reconciliation status, and configuration checks against YANG modules | [MCP Server for AAP overview](https://docs.redhat.com/en/documentation/red_hat_ansible_automation_platform/2.6/extend-con_about_ansible_mcp_server); [About Red Hat OpenShift GitOps](https://docs.redhat.com/en/documentation/red_hat_openshift_gitops/1.19/html/understanding_openshift_gitops/about-redhat-openshift-gitops); [RFC 7950](https://www.rfc-editor.org/rfc/rfc7950) |
| Corpus | Vendor release notes, upgrade guides, MOPs, and past upgrade outcomes in retrieval, each with a usage-rights entry, because the card's training leaves out vendor and operator configuration documents | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#telecommunications-data-not-included-in-training) |
| Agent job access | The names of the job-status tools the agent's role may call on the MCP Server for AAP, with job output and job-event tools denied at the gateway | [MCP Server for AAP overview](https://docs.redhat.com/en/documentation/red_hat_ansible_automation_platform/2.6/extend-con_about_ansible_mcp_server) |
| Rollback in a deny window | A lab test with a deny window active: the rollback job turns on the manual-sync override, syncs the revert, restores the override in an always step, and an alert fires if the override stays on | [Argo CD sync windows](https://argo-cd.readthedocs.io/en/stable/user-guide/sync_windows/) |
| Language scope | Tests in every language your release notes and change records use, because the card's quality claims cover English text only | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#supported-language-and-modality) |

## Governance

Each action request passes the [decision gate](../../../architecture/decision-gate.md), and the outcome never exceeds the policy ceiling for its class.

| Action | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|
| Read tools, `read` | LOOK | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Ticket or alert note, `notify` | NOTIFY, from the assist stage up | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Propose a fix as a pull request, `write_low` | REVIEW from the recommend stage up | The reviewer's merge is the approval, written to the audit record | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Run a patch, certificate rotation, or listed configuration change, `write_low` | REVIEW from the recommend stage up, then ACT at the act stage within the Ceiling for low-risk writes, after the Canary window and once the gate takes the hold inputs; REVIEW only on GitOps-managed CNFs | The `approver` role while the outcome is REVIEW | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Run a minor or major upgrade, `write_high` | REVIEW only, from the recommend stage up | The `approver` role | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Run the paired rollback job after a failed post-check (rollback label, or a weak label on a rollback-safe class) | Covered by the upgrade's gate outcome; no new gate call | None beyond the upgrade's approval | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Hold a failed workload in place (escalate) | REVIEW from the recommend stage up | The `approver` role | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Freeze further upgrades of a workload and hold it in place for the `approver` | STOP; a STOP that arrives while a rollback job is already running never cancels it | A person clears the freeze | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Hold an upgrade | STOP or LOOK | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| Change types eligible for ACT | Which low-risk change classes may ever reach the act stage; minor and major upgrades never do | Risk owner | Review failed upgrades per change class with SMEs and list only reversible classes with a tested rollback job |
| Shadow agreement floor | How often shadow outcomes must match what people did before a use case moves to assist | Risk owner, with SME review | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): compare shadow outcomes with logged human actions over a window the risk owner sets |
| Canary window | How long, and over how many requests, a raised ceiling runs on a small share of traffic | Risk owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): size the window to hold enough state-changing requests to bound the false-ACT rate |
| Minimum ACT probability for the act stage | The lowest calibrated ACT probability at which the act stage may run a playbook alone | Risk owner, with SME review | Evaluation and acceptance calibration: fit on an operator gate set labelled by SMEs, and check calibration error |
| Override rate ceiling | The share of human overrides that sends a use case back one stage | Business owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): count overrides per use case and action class in the trace |
| Decision false-ACT budget | The highest false-ACT rate accepted on state-changing proposals | Risk owner | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md#false-act-method): use the false-ACT method, with a gate set large enough for the rule of three |
| Ceiling for low-risk writes | The highest outcome for reversible changes such as a patch | Risk owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): raise it only after a canary window with no false ACT label |
| Ceiling for high-risk writes | The highest outcome for changes that are hard to reverse or affect many customers | Risk owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): keep it at REVIEW until the risk owner signs off on canary evidence |
| Required approver role per action class | Which role approves REVIEW for each action class | Risk owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): check approval times and overrides per class in the trace |
| Label-mass floor | The lowest label mass at which the gate trusts the readout | Platform team, with SME review | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): measure label mass on the operator gate set and set the floor below normal readouts |
| Non-inferiority margin | The largest drop against the incumbent that still counts as no worse | Risk owner | Run candidate and incumbent on identical items and set the margin from the run-to-run noise |

This page gives no default values. Each owner sets the value with SME review and versions it with the policy that `policy_version` names.

| Activity | Responsible | Accountable | Consulted | Informed |
|---|---|---|---|---|
| Approve a REVIEW request | Approver | Business owner | SME | Operations engineer |
| Change a policy ceiling | Operations engineer | Risk owner | Change board and SME | Business owner |
| Promote a use case to the next stage | Approver | Risk owner | SME | Platform team |
| Drop a use case back a stage | Approver | Risk owner | Platform team | Security |
| Approve a canary | Approver | Risk owner | Model owner | Security |

## Sources

Each key claim links its source, as set out in [the Sources table](../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | At Level 3 the system also shares analysis and decision, and levels apply to selected scenarios | project documentation | [TM Forum Autonomous Networks whitepaper](https://www.tmforum.org/wp-content/uploads/2019/05/22553-Autonomous-Networks-whitepaper.pdf) |
| 2 | The 31B training mixture holds general tool-calling examples but no telecom-specific MCP or tool-calling examples | model card | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT) |
| 3 | The 31B has not been evaluated for closed-loop completion of operational telecom tasks, and needs task-specific evaluation with outcome-based scoring before any non-supervised use | model card | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT) |
| 4 | The 31B training leaves out vendor command and configuration guides, operator configuration records, and change-approval tooling | model card | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#telecommunications-data-not-included-in-training) |
| 5 | OTel 2.0 targets English, and all quality claims in the 31B card are text-only | model card | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#supported-language-and-modality) |
| 6 | The Decision model reads decisions from label probabilities and uses them for confidence thresholds and routing, on vLLM 0.26 or 0.30 on ROCm or CUDA; its recipe starts a server with no authentication | model card | [OTel-2.0-Decision-26B-A4B-4bit model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) |
| 7 | The Decision evaluation covers English text only; validate on your own human-labelled data, don't assume calibrated probabilities, and keep human review for consequential decisions | model card | [OTel-2.0-Decision-26B-A4B-4bit model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit#limitations-and-responsible-use) |
| 8 | The Classification model has a classification head over eight root-cause classes, trained on the synthetic TeleLogs dataset for 5G root cause analysis | model card | [OTel-LLM-8.3B-Classification model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-8.3B-Classification) |
| 9 | In the default read-only access level, the MCP Server for AAP lets the agent retrieve data such as logs and inventory, but not launch jobs or modify configurations | Red Hat guidance | [MCP Server for AAP overview](https://docs.redhat.com/en/documentation/red_hat_ansible_automation_platform/2.6/extend-con_about_ansible_mcp_server) |
| 10 | OpenShift GitOps compares the specified state of configurations in Git with their live state on the cluster, and reports configurations that deviate | Red Hat guidance | [About Red Hat OpenShift GitOps](https://docs.redhat.com/en/documentation/red_hat_openshift_gitops/1.19/html/understanding_openshift_gitops/about-redhat-openshift-gitops) |
| 11 | YANG models configuration data, state data, remote procedure calls, and notifications for network management protocols | project documentation | [RFC 7950](https://www.rfc-editor.org/rfc/rfc7950) |
| 12 | The Red Hat Best Practices Test Suite for Kubernetes runs test cases that check whether CNFs follow best practices for deployment on Red Hat OpenShift | project documentation | [Red Hat Best Practices Test Suite for Kubernetes](https://github.com/redhat-best-practices-for-k8s/certsuite) |
| 13 | The closed-loop offline replay runs the gate pattern on recorded incidents with recorded Decision labels and no model, including approval, run, verify, rollback, and audit jobs | project documentation | [Closed-loop incident handling folder](https://github.com/ravisharma5/otel-telco-blueprints-impl/tree/main/closed-loop-incident-handling) |
| 14 | Sync windows block or allow syncs, deny windows override allow windows, and a window can allow an override for manual syncs | project documentation | [Argo CD sync windows](https://argo-cd.readthedocs.io/en/stable/user-guide/sync_windows/) |
| 15 | Argo CD cannot roll back an app with automated sync enabled, and does not retry a failed sync of the same commit unless a retry policy is set | project documentation | [Argo CD automated sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/) |
| 16 | TALM approves install plans for subscription policies through a `ClusterGroupUpgrade`, may upgrade through intermediate versions, and combines its cluster list and selectors into one list | project documentation | [TALM for cluster updates](https://docs.okd.io/4.21/edge_computing/cnf-talm-for-cluster-upgrades.html) |
| 17 | O1 software management lets a consumer ask a physical network function to download, install, and activate software; functions deployed on cloud platforms are instantiated through O2 | project documentation | [O-RAN O1 interface specification, ETSI TS 104 043](https://www.etsi.org/deliver/etsi_ts/104000_104099/104043/11.00.00_60/ts_104043v110000p.pdf) |
| 18 | A cert-manager `Certificate` reports the expiry of its stored certificate in `status.notAfter` | project documentation | [cert-manager API reference](https://cert-manager.io/docs/reference/api-docs/) |
| 19 | The Safety model answers from the retrieved context or returns a fixed abstain sentence | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |

## Deploy and verify

Apply these settings in order.

1. Pin the current checkpoint for each slot (2.0 for the LLM and Decision slots) through intake ([PB-01](../../../platform/intake-model-selection/README.md)), and record each revision and licence chain in the model registry.
2. Deploy the slots with the flags from What you need, run the tool-call smoke test, and connect the read tools behind the gateway.
3. Load the capability register, with every minor and major upgrade as `write_high`, and the Governance parameters, with every class at the shadow stage.
4. Run PB-02 operator offline acceptance on replayed past upgrades with stateful mocks, trajectory checks, and the false-ACT method, then promote through the PB-06 stage register.
5. Swap: take OTel 2.5 through intake when its model cards are published, and re-run the ladder in paired runs on identical items against the Non-inferiority margin.

| Check | PB-02 gate or parameter |
|---|---|
| ACT labels on upgrades whose ground truth is not ACT stay within budget | Decision false-ACT budget |
| Shadow outcomes match what people did on past upgrades | Shadow agreement floor |
| Only listed change classes ever reach ACT | Change types eligible for ACT |
| Gate label mass stays over the floor, and a weak post-check label falls back to rollback | Label-mass floor |
| Each replayed upgrade passes the trajectory checks, such as no unnecessary writes and a post-check after every upgrade | [Trajectory checks](../../../platform/evaluation-acceptance/README.md#trajectory-checks) |
| A candidate checkpoint is no worse than the pinned baseline on identical items | Non-inferiority margin |

- Agent-school: 301 adds an approval gate to a closed loop, and 401 governs skills and capability manifests, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)
- Reference implementation: the gate pattern this recipe reuses runs end to end in the [closed-loop offline quickstart](https://github.com/ravisharma5/otel-telco-blueprints-impl/tree/main/closed-loop-incident-handling), which replays incidents, not upgrades
- Related: the [MOP validation](../../network-operations/mop-validation/README.md) recipe reviews automation changes, and the [Software onboarding and CVE review](../../security/software-onboarding-cve-review/README.md) entry drafts the permit first

## Limitations

- It never runs a minor or major upgrade without approval; every `write_high` request goes to REVIEW.
- It acts alone only on low-risk classes, after they earn the act stage and the gate takes the hold inputs.
- The 2.0 baseline is yours to record; the 31B card says closed-loop work hasn't been evaluated.
- The shipped Classification classes come from the synthetic TeleLogs dataset, so retrain the head on your failure taxonomy first.
- The AI Act class is your legal team's call, recorded in the [classification record](../../../platform/compliance-operating-model/README.md).
