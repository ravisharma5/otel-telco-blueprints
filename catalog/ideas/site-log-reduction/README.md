---
id: "UC-OPS-10"
type: "use-case"
title: "Site log reduction"
doc_status: done
domain: "network-operations"
flagship: false
depth: "entry"
adaptation:
  rung: "retrieval"
  expertise: ["golden-set", "corpus"]
  bring:
    - {item: "Sample of site log lines with known patterns", domains: ["ran", "vran-oran"], mechanism: "rag-corpus"}
    - {item: "Retention period and forwarding rules per log type", domains: ["ran", "vran-oran"], mechanism: "gate-policy"}
    - {item: "Known log patterns your engineers already track", domains: ["ran", "vran-oran"], mechanism: "rag-corpus"}
sandbox:
  fit: "none"
  why: "Groups log lines on site; the agent runs no code"
otel_slots: ["embedding"]
autonomy_ceiling: "inform"
placement_tier: ["far-edge"]
one_liner: "Groups repeated log lines on the cell-site server and forwards counts, samples, and new-pattern flags instead of every line. Informs only and never changes the network. Depends on the Embedding slot running on CPU at the site."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-08", "PB-10", "PB-11"]
clarity_reviewed: "2026-12-02"
agent_school: []
card:
  goal: "incidents"
  summary: "Groups repeated log lines at the cell site and forwards counts, samples, and new-pattern flags, so new patterns surface early."
  outcome: "Less log traffic leaves each site, and new patterns reach the NOC as early signals."
  audience: "Operations engineers, platform teams, and risk owners who run cell sites"
  measures: ["Log GB forwarded per site daily", "New patterns flagged early"]
  risk: "A grouping that hides a rare line can delay a fault."
placement:
  far-edge: {runs: ["embedding"], note: "Embedding groups repeated log lines on the cell-site server."}
  regional: {runs: [], note: "Receives counts, samples, and new-pattern flags; no model runs here."}
  core: {runs: [], note: "Not used: grouping happens at the site."}
idea:
  why: "Template mining such as Drain is the usual baseline for log reduction, and embedding clusters can hide the rare line that matters in an outage."
  promote:
    - "A measured comparison with template mining on your own site logs"
    - "Evidence that no rare fault line is hidden, on replayed incidents"
    - "Measured CPU and memory use on a DU server under vDU load"
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# Site log reduction

<!-- generated:idea start -->

> **Exploration idea, not a recipe.** Try it, test it, and contribute back. [How to promote an idea](../index.md#promote-an-idea).

**Why it's an idea.** Template mining such as Drain is the usual baseline for log reduction, and embedding clusters can hide the rare line that matters in an outage.

**What would promote it:**

- [ ] A measured comparison with template mining on your own site logs
- [ ] Evidence that no rare fault line is hidden, on replayed incidents
- [ ] Measured CPU and memory use on a DU server under vDU load

<!-- generated:idea end -->

## At a glance

| Field | Value |
|---|---|
| One-liner | Groups repeated log lines on the cell-site server and forwards counts, samples, and new-pattern flags instead of every line. Informs only and never changes the network. Depends on the Embedding slot running on CPU at the site. |
| Problem | Every site ships every log line upstream, and new patterns hide in the repeats; the KPI is log GB forwarded per site per day |
| Audience | Operations engineers, platform teams, and risk owners who run cell sites |
| OTel slots | `embedding`: turns each log line into a vector so repeated lines group together |
| Autonomy ceiling | Inform |
| Placement tier | Far edge |
| Agent-school courses | None: no agent-school course covers this use case yet. See the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md) |

## Problem and value

Site link capacity, hub storage, and NOC log-store costs grow with every site, and a new pattern is buried among lines that repeat all day.
This entry groups repeated lines on the cell-site server and forwards a sample of each group with its count, and it flags lines that fit no known group.
The ROI measure is GB per day per site, times the number of sites, times cost per GB; you supply all three, the entry claims no saving, and you measure against a baseline with the [PB-10](../../../platform/compliance-operating-model/README.md#staged-rollout-and-roi) measures.

## How it works

1. The log collector on the cell-site server sends platform log lines to a log-grouper on the same server. The sources are the PTP, SR-IOV, and `kube-system` pods and the kubelet, CRI-O, and kernel journal.
2. The grouper masks variable fields such as timestamps, IDs, addresses, and numbers. State words such as `s0`, `LOCKED`, and `FREERUN` stay.
3. A template cache counts repeats. A cached template never reaches the model.
4. A state-word rule flags state changes without the model. A template that differs from a cached one only in a state word is new, and a template with a non-locked state word is flagged in every window.
5. The Embedding slot compares the other unseen templates with the group centers. A template below the similarity threshold opens a new group.
6. The grouper forwards one record per group per window, with a count, samples, and the new-pattern flag.
7. Error, state, and audit lines never depend on the grouper. They stay on the raw path and reach the NOC when the grouper is down.

### Worked example: a PTP clock leaves the locked state

At `site-0417`, `phc2sys` writes an offset line with servo state `s2` every second; its template is cached, so each window shows one group and a count. Then the lines switch to `s0` and the clock state moves from LOCKED to FREERUN. The grouper flags the `s0` template as a new pattern in every window without an embedding call, and the lines stay raw because they carry a state marker.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| `ptp4l` and `phc2sys` in the `linuxptp-daemon` pod, namespace `openshift-ptp` | Container logs | Red Hat OpenShift Logging (`ClusterLogForwarder`) as the log collector, or the Red Hat build of OpenTelemetry Collector; replaceable | Continuous |
| SR-IOV Network Operator and `kube-system` pods | Container logs | The same log collector | Continuous |
| kubelet, CRI-O, and the kernel | Node journal | The same log collector | Continuous |

Logs are read on the site server, not over O-RAN O1, which carries management services. Once DU and CU logs are in scope, the NOC can fetch their files through O1 file management when a new-pattern flag fires.
The reference forwarder sends `infrastructure` and `audit` logs raw to Kafka, so there is no site-link saving until that pipeline changes. This design adds a drop filter to it and two grouper pipelines to the same `instance`, a deviation from the RAN DU reference design that you record.

### Preparation

- Masking runs before the cache and covers timestamps, pod UIDs and name suffixes, the hostname, IP and MAC addresses, PCI bus IDs, hex IDs, interface names, and numbers that are not state words.
- State words stay: servo states `s0` to `s2`, `LOCKED`, `HOLDOVER`, `FREERUN`, `ptp4l` port states, the clock class, and link `up` or `down`.
- Never reaches the model: raw lines, lines at `err` level or higher, audit and security logs, and cached templates.

### Model call

`embedding`: `POST /v1/embeddings`, with `model`, `input` as a list of masked templates, and `encoding_format`.

```json
{"model": "otel-embedding", "encoding_format": "float",
 "input": ["phc2sys[<NUM>]: [<CONF>] CLOCK_REALTIME phc offset <NUM> s2 freq <NUM> delay <NUM>",
           "sriov-network-config-daemon: <TIME> interface <IF> link state changed"]}
```

```json
{"object": "list", "model": "otel-embedding",
 "data": [{"index": 0, "embedding": [0.0213, -0.0442, 0.0117]},
          {"index": 1, "embedding": [0.0381, -0.0120, 0.0094]}]}
```

The grouper compares each vector with every group center by cosine similarity; below the new-pattern similarity threshold, a template opens a new group with `new_pattern: true`. The CPU image `vllm-cpu-rhel9` serves OTel-Embedding-22M in pooling mode, pinned to a commit with `--revision`.

### Output and destination

| Output | Fields | Destination |
|---|---|---|
| One record per group per window | Template, count, first and last seen, up to three sample lines with identifiers masked and numbers kept, `new_pattern`, embedding revision | Your Kafka endpoint on its own topic over TLS, then your NOC log store |

### Safety valves

- The drop filter takes a line off the raw Kafka path only with a routine level (`warn`, `notice`, `info`, `debug`, `trace`) and no error or state marker, so `err` lines, lines with no level, and state lines keep going raw.
- Audit and security logs never reach the grouper: its pipelines skip `audit`, and the journal pipeline keeps only kubelet, CRI-O, and kernel records.
- If `/v1/embeddings` fails, the grouper forwards unseen-template lines raw up to a per-window cap you set, then counts only, and raises a flag.
- With the site link down, unsent windows wait on a local volume you size; when it fills, the newest windows and counts stay, and a flag goes up.
- The drop filter goes on only after the grouper output reports ready and receives lines.

### Build versus deploy

| Part | Build or deploy | Notes |
|---|---|---|
| Log-grouper: masking, state-word rule, template cache, group store with a center per group, and a windowed forwarder with a raw-forward cap | Build | Platform team |
| Masking rules for each log source: kept state words and level rules | Build | Operations engineer |
| A labelled sample of site log lines, a replay set with injected rare fault lines, and the threshold tuned on it | Build | Model owner |
| Log collector with the changed `ClusterLogForwarder`, recorded as a deviation | Deploy | Red Hat OpenShift Logging |
| CPU inference engine with OTel-Embedding-22M pinned by revision | Deploy | Red Hat AI Inference (vLLM), image `vllm-cpu-rhel9` |
| NOC log store | Deploy | Your choice |

The flow has no LLM, no agent, and no decision gate.

## What you need

- [ ] Models: OTel-Embedding-22M, with OTel-Embedding-335M as the fallback if grouping recall is too low, chosen in [PB-01](../../../platform/intake-model-selection/README.md) and pinned by revision with its licence chain recorded
- [ ] Platform blueprints: evaluation ([PB-02](../../../platform/evaluation-acceptance/README.md)), serving and placement ([PB-04](../../../platform/serving-routing-placement/README.md)), integration ([PB-05](../../../platform/integration/README.md)), and compliance ([PB-10](../../../platform/compliance-operating-model/README.md))
- [ ] Components: one product for each role in the components table
- [ ] Integrations: the changed `ClusterLogForwarder` on the site server, recorded as a deviation from the RAN DU reference design, and forwarding to your NOC log store
- [ ] Tools and data: platform logs only; audit and security logs keep their own path and never pass through this flow
- [ ] Embedding revision: a new embedding checkpoint changes every group, so record the revision with the group set
- [ ] Prerequisites: exclusive cores for the grouper and engine on the cell-site single-node OpenShift server, from isolated cores the vDU does not use; reserved cores stay with platform pods ([Servers shared with a vDU](../../../architecture/placement.md#servers-shared-with-a-vdu)); the [CPU inference guide](https://docs.redhat.com/en/documentation/red_hat_ai_inference/3.5/html/getting_started/about-cpu-inference_getting-started) says CPU inference works best with models under 3 billion parameters, and Red Hat AI publishes the MiniLM base model of [OTel-Embedding-22M](https://huggingface.co/farbodtavakkoli/OTel-Embedding-22M) as a build tagged for CPU servers ([model card](https://huggingface.co/RedHatAI/all-minilm-l6-v2))
- [ ] Placement: the far edge runs Embedding on the cell-site server.

| Component role | Red Hat product used |
|---|---|
| Site server platform | Single-node OpenShift |
| Inference engine for the Embedding slot | Red Hat AI Inference (vLLM), CPU image `vllm-cpu-rhel9` |
| Log store at the NOC | Your choice; this design names no product |

Key flags for each slot, copied from [PB-04](../../../platform/serving-routing-placement/README.md#key-flags-per-slot).

```text
# Embedding, 22M to 335M (BERT family; no --convert)
--runner pooling                           # endpoint /v1/embeddings
```

Any component can be replaced. The Red Hat products named here show one way to build this design.

### What you bring

<!-- generated:what-you-bring start -->

| Model change | Your expertise | How far to climb |
|---|---|---|
| No model change: retrieval over your corpus | A golden set your experts label; your domain corpus | Configure first, and train only on a measured gap, as [PB-03 Adaptation](../../../platform/adaptation/README.md) sets out |

| Item | Network component | Mechanism | Owner | Matrix row |
|---|---|---|---|---|
| Sample of site log lines with known patterns | RAN; vRAN and O-RAN | RAG corpus | RAN: Operations engineer; vRAN and O-RAN: Platform team | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [vRAN and O-RAN](../../../platform/bring-your-own-data/README.md#domain-vran-and-o-ran) |
| Retention period and forwarding rules per log type | RAN; vRAN and O-RAN | Gate and action-layer policy | Risk owner | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [vRAN and O-RAN](../../../platform/bring-your-own-data/README.md#domain-vran-and-o-ran) |
| Known log patterns your engineers already track | RAN; vRAN and O-RAN | RAG corpus | RAN: Operations engineer; vRAN and O-RAN: Platform team | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [vRAN and O-RAN](../../../platform/bring-your-own-data/README.md#domain-vran-and-o-ran) |

<!-- generated:what-you-bring end -->

### Sandbox

<!-- generated:sandbox start -->

| Sandbox fit | Trigger on this page | Where to read |
|---|---|---|
| Base sandbox only: the agent reads through the gateways, so the six sandbox controls and the gateway screen are enough | Groups log lines on site; the agent runs no code | [PB-08: when a use case needs a sandbox](../../../platform/security-identity-sandbox/README.md#when-a-use-case-needs-a-sandbox) |

<!-- generated:sandbox end -->

### What you must add

| Gap | What you add | Source |
|---|---|---|
| Forwarder change | A lab test of the changed forwarder: every audit record reaches Kafka, no security line reaches the grouper, and error and state lines keep reaching Kafka while the grouper is down | [Reference ClusterLogForwarder](https://github.com/openshift-kni/telco-reference/blob/main/telco-ran/configuration/reference-crs/cluster-logging/ClusterLogForwarder.yaml) |
| Task data | A sample of your site log lines labelled with the pattern each belongs to, because the card trains the model to retrieve document passages, not to group log lines | [OTel-Embedding-335M model card](https://huggingface.co/farbodtavakkoli/OTel-Embedding-335M#intended-use) |
| Evaluation | A replay of your site logs with injected rare fault lines, compared with Drain using the same masking and state-word rule; keep the Embedding slot only if it beats Drain | [Drain log parsing paper](https://jiemingzhu.github.io/pub/pjhe_icws2017.pdf) |
| Language scope | Tests on log lines in every language your equipment writes, because the card's claims cover English text only | [OTel-Embedding-335M model card](https://huggingface.co/farbodtavakkoli/OTel-Embedding-335M#limitations-and-responsible-use) |

## Governance

Every outcome is LOOK. The ceiling is inform, and nothing reaches the [decision gate](../../../architecture/decision-gate.md), because the flow changes no network state.

| Action | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|
| Forward counts, samples, and new-pattern flags | LOOK | None: the NOC reads the forwarded summary | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| New-pattern similarity threshold | The similarity under which an unseen template opens a new group instead of joining one | Model owner | Replay site logs with injected rare fault lines, raise it until every injected line is flagged, and confirm it on a held-out replay set |

This page gives no default values. Each owner sets the value with SME review and versions it with the policy that `policy_version` names.

## Sources

Each key claim links its source, as set out in [the Sources table](../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | OTel-Embedding-335M is meant to retrieve chunks from telecom documents as the retrieval stage of a RAG pipeline | model card | [OTel-Embedding-335M model card](https://huggingface.co/farbodtavakkoli/OTel-Embedding-335M#intended-use) |
| 2 | The OTel embedding release is English-only and mainly text | model card | [OTel-Embedding-335M model card](https://huggingface.co/farbodtavakkoli/OTel-Embedding-335M#limitations-and-responsible-use) |
| 3 | vLLM serves embedding models in pooling mode, where the embed task returns one vector for each input | project documentation | [vLLM pooling models](https://docs.vllm.ai/en/latest/models/pooling_models/) |
| 4 | Red Hat AI Inference ships a CPU image, `vllm-cpu-rhel9` | Red Hat guidance | [Red Hat AI Inference release notes](https://docs.redhat.com/en/documentation/red_hat_ai_inference/3.5/html/release_notes/rhaii-350-ga-release-notes_release-notes) |
| 5 | Log parsing turns unstructured log messages into structured events, and Drain parses streaming logs online with a fixed-depth tree | research | [Drain log parsing paper](https://jiemingzhu.github.io/pub/pjhe_icws2017.pdf) |
| 6 | The RAN DU reference design pins platform pods to reserved cores, and unreserved cores stay allocatable for workloads | Red Hat guidance | [RAN DU reference design](https://docs.redhat.com/en/documentation/openshift_container_platform/4.20/html/scalability_and_performance/telco-ran-du-ref-design-specs) |
| 7 | Red Hat AI Inference serves models on x86_64 CPUs from its CPU image, and CPU inference works best with models under 3 billion parameters | Red Hat guidance | [CPU inference guide](https://docs.redhat.com/en/documentation/red_hat_ai_inference/3.5/html/getting_started/about-cpu-inference_getting-started) |
| 8 | OTel-Embedding-22M has 22M parameters and a sentence-transformers MiniLM base model | model card | [OTel-Embedding-22M model card](https://huggingface.co/farbodtavakkoli/OTel-Embedding-22M) |
| 9 | Red Hat AI publishes that MiniLM model as a text-embedding ModelCar build with a CPU server hardware tag | model card | [Red Hat AI MiniLM model card](https://huggingface.co/RedHatAI/all-minilm-l6-v2) |
| 10 | The RAN DU reference design collects far-edge logs for remote analysis with the Cluster Logging Operator, collects no DU or CU workload logs, and asks that each deviation be analyzed and documented | project documentation | [RAN DU reference design specification](https://docs.okd.io/4.21/scalability_and_performance/telco-ran-du-rds.html) |
| 11 | The reference ClusterLogForwarder sends `audit` and `infrastructure` logs to a Kafka output in one pipeline | Red Hat guidance | [Reference ClusterLogForwarder](https://github.com/openshift-kni/telco-reference/blob/main/telco-ran/configuration/reference-crs/cluster-logging/ClusterLogForwarder.yaml) |
| 12 | A drop filter drops a record when every condition of one of its tests matches, the `infrastructure` input selects container or node sources, and an output carries its own `tls` block | project documentation | [ClusterLogForwarder API reference](https://github.com/openshift/cluster-logging-operator/blob/master/docs/reference/operator/api_observability_v1.adoc) |
| 13 | Log records carry a normalized level such as `warn`, `err`, or `unknown`, and journal records carry the systemd unit and transport | project documentation | [ViaQ data model](https://github.com/openshift/cluster-logging-operator/blob/master/docs/reference/datamodels/viaq/v1.adoc) |
| 14 | The `linuxptp-daemon` pod in `openshift-ptp` runs `ptp4l` and `phc2sys`, and the clock state is LOCKED inside the offset thresholds and FREERUN outside them | project documentation | [Configuring PTP devices](https://docs.okd.io/4.21/networking/advanced_networking/ptp/configuring-ptp.html) |
| 15 | O1 carries management services, and a managed element keeps logs as files that a consumer lists and transfers through file management | project documentation | [O-RAN O1 interface specification, ETSI TS 104 043](https://www.etsi.org/deliver/etsi_ts/104000_104099/104043/11.00.00_60/ts_104043v110000p.pdf) |
| 16 | The embeddings API takes a string or a list of strings as `input` and returns `data` items with `index` and `embedding` | project documentation | [vLLM embedding models](https://docs.vllm.ai/en/latest/models/pooling_models/embed/) |
| 17 | The Red Hat build of OpenTelemetry Collector reads pod log files with the `filelog` receiver, on a host-access setup with its own security context constraints | Red Hat guidance | [Configuring the Collector](https://docs.redhat.com/en/documentation/red_hat_build_of_opentelemetry/3.8/html-single/configuring_the_collector/index) |

## Deploy and verify

Apply these settings in order; the reference forwarder stays unchanged until the lab checks pass.

1. Pin OTel-Embedding-22M to a commit through intake ([PB-01](../../../platform/intake-model-selection/README.md)), and record the revision with the group set.
2. Deploy the engine and the grouper as Guaranteed pods on isolated cores the vDU does not use, and check vectors against `sentence-transformers`.
3. Add the grouper inputs, filters, output, and pipelines to the reference `instance`, so one collector runs.
4. Run the lab checks in the verification table, then add the drop filter to the reference pipeline and record the deviation.
5. Replay site logs with injected rare fault lines, set the threshold, and compare with Drain.

| Check | PB-02 gate or parameter | Owner |
|---|---|---|
| Serving vectors match `sentence-transformers` vectors on held-out masked lines | [Intake and smoke](../../../platform/evaluation-acceptance/README.md) | Platform team |
| Every audit record reaches Kafka, and no security line reaches the grouper | Forwarder lab test | Platform team |
| Error and state lines keep reaching Kafka with normal delay while the grouper is down | Forwarder lab test | Platform team |
| DU timing with the flow running matches a run without it | Platform latency tests | Platform team |
| Every injected rare fault line is flagged as a new pattern on a held-out replay set | New-pattern similarity threshold | Model owner |
| Grouping beats Drain with the same masking and state-word rule | [Operator offline acceptance](../../../platform/evaluation-acceptance/README.md) | Model owner |

- Agent-school: no course covers this use case yet, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)

## Limitations

- It never changes network state; every outcome is LOOK.
- It keeps no raw archive on site; pod logs rotate on the node.
- It covers platform logs only; DU, CU, radio unit, and site router logs are open points.
- CPU and memory use beside a vDU is unmeasured; with no free isolated cores, embedding moves to the regional tier.
- The models are trained to retrieve English passages, so the Embedding slot may add nothing over Drain; claims cover English only.
- The AI Act class is your legal team's call, recorded in the classification record.
