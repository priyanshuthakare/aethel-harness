# Hermit and Harness²

Aethel runs two fixed upstream demos through Docker Desktop’s Linux engine. The image is tagged with the Hermit revision and validates both method pins before running. Native Windows can import both packages, but execution requires the POSIX `fcntl` module.

```powershell
python aethel.py hermit status
python aethel.py hermit offline
python aethel.py hermit harness2-demo
```

The Hermit command runs upstream `check`, baseline `eval`, `train`, final `eval`, and `deploy` on the official first-training example. It writes a fresh run directory under `.aethel/hermit/` with logs, fixtures results, the learned adapter and a Codex `AGENTS.md` in a separate export. The Harness² command first runs Hermit’s actual `Harness2UpstreamEvolver.setup` with Codex ChatGPT editor parameters, then invokes Google’s deterministic demo at `k=1` in parallel-composition mode. This mode is the upstream method variant. It does not launch model sessions.

The Docker runtime uses a read-only root, non-root UID, no network, no added capabilities and one freshly created writable output directory. The official Hermit example uses its stock best-effort inner sandbox setting. Docker provides the outer isolation for these trusted fixtures. Untrusted learner runs require a separate executor with usable bubblewrap or an equivalent reviewed isolation boundary.

## Rebuild

Run from the workspace root using the existing local source checkout. For a fresh checkout, clone Hermit into `upstream/hermit`, fetch the full revision below, and check it out detached. Both source pins are in [upstream.lock.toml](../integrations/hermit/upstream.lock.toml).

```powershell
$source = Join-Path $PWD 'upstream/hermit'
$hermit = '8281daebf1f6af8b9531d13495926bf3fb9d7e3a'
$harness2 = '1cfe254e8d25b15f37048c3730134686abe60335'
if ((git -C $source rev-parse HEAD) -ne $hermit) { throw 'Hermit pin mismatch' }
git -C $source diff-index --quiet HEAD --
if ($LASTEXITCODE -ne 0) { throw 'Hermit source has tracked changes' }
$base = 'docker.io/library/python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016'
docker build --build-arg "PYTHON_IMAGE=$base" --build-context "hermit=$source" `
  --label "org.opencontainers.image.revision=$hermit" `
  --label "org.aethel.harness2.revision=$harness2" `
  --tag "aethel-hermit:$($hermit.Substring(0,7))" integrations/hermit
```

The image installs Hermit’s official `harness2` dependency group. On Linux directly, the equivalent is `uv pip install -e . --group harness2` from the pinned Hermit checkout, using Python 3.12 or 3.13 in a virtual environment. [Hermit installation](https://infini-ai-lab.github.io/hermit/docs/get-started/installation.html)

## Live plan

Hermit supports Codex ChatGPT acting through `agent.base: codex` and `agent.model.login: chatgpt`. The pinned Harness² method supports Codex ChatGPT editors through `evolver.params.backend: codex`, `evolver.params.login: chatgpt` and the verified model name. Both roles need a supported Codex file-based login in the execution environment. Use interactive Codex login there. Native Windows login was verified and the cache file’s existence checked. Its contents were never read, transferred or mounted into the demos. [Subscription setup](https://infini-ai-lab.github.io/hermit/docs/tutorials/codex-plan.html) · [Harness² method](https://infini-ai-lab.github.io/hermit/docs/methods/harness2.html)

The one-task Harness² plan starts with one reference execution, two probes and a composed execution, plus two editor sessions, one composer and one reflector. That is four acting runs and four editor-side sessions for one task at `k=1`, before any infra retry or independent evaluation. Use concurrency one and require a verified aggregate cap before starting. The official Codex research recipe runs deployed hooks with a trust-bypass flag in disposable acting environments. Aethel’s host executor keeps hooks disabled. Live enablement requires a credential-isolated, allowlisted egress setup, bounded retries and explicit approval. [Pinned upstream subscription recipe](https://github.com/Infini-AI-Lab/hermit/blob/8281daebf1f6af8b9531d13495926bf3fb9d7e3a/examples/officeqa/harness2_stream/run_codex_luna.yaml)

## Prepare the custom one-task run

```powershell
python aethel.py hermit prepare
python aethel.py hermit network-check
```

The preparation command validates and deploy-checks a seed using upstream `harness2-codex@1.1`, loads the actual Hermit schema and runs `Harness2UpstreamEvolver.setup` without opening a model session. It stages one invoice-normalization task and a separate held-out fixture. The trusted scorer uses strict JSON, integer output values and zero judge feedback. Keep the `private/` directory outside model-visible mounts. Future preflight must resolve the private-path probe relative to the generated case directory.

The disposable network check uses the pinned upstream CONNECT proxy. It verifies that a worker on an internal network has no default IPv4 route and receives HTTP 403 for unlisted hosts and plain HTTP. It never dials the approved model hosts and does not expose a port to the host. The actor image includes Linux Codex 0.177.1 and the pinned Hermit egress script. Rebuild it with the source and base from the earlier rebuild step.

```powershell
$vendor = Join-Path $PWD 'upstream/codex-linux-0.177.1/package/vendor/x86_64-unknown-linux-musl'
docker build --file integrations/hermit/Dockerfile.actor --build-arg "PYTHON_IMAGE=$base" `
  --build-context "hermit=$source" --build-context "codex=$vendor" `
  --label 'org.opencontainers.image.revision=68bee04c62461278e97c4b88a9b04770aaa8539b' `
  --label "org.aethel.hermit.revision=$hermit" `
  --tag aethel-codex-experiment:0.177.1 integrations/hermit
```

The pinned actor factory drops `plan_rerun` when constructing the Codex Base Agent. It also creates acting workers in separate processes, so a coordinator-local counter cannot enforce the plan. The pinned editor stages the CLI home under its work directory and relies on the outer bubblewrap sandbox for shell access. Future live execution needs a process-independent session admission gate and a credential isolation check using only dummy material. The four acting and four editor-side sessions are a budget estimate until both gates pass. Guarded egress for authenticated traffic and user approval remain required. [Actor settings](https://github.com/Infini-AI-Lab/hermit/blob/8281daebf1f6af8b9531d13495926bf3fb9d7e3a/hermit/agent/acting/workspace.py#L579-L587) · [Actor worker](https://github.com/Infini-AI-Lab/hermit/blob/8281daebf1f6af8b9531d13495926bf3fb9d7e3a/hermit/isolate.py#L674-L709) · [Editor channel](https://github.com/Infini-AI-Lab/hermit/blob/8281daebf1f6af8b9531d13495926bf3fb9d7e3a/hermit/agent/evolver/methods/harness2_upstream/channel.py#L125-L149)

## Validate launch guard components

```powershell
python aethel.py hermit budget-check
python aethel.py hermit credential-check
python aethel.py hermit credential-check --nested
```

The budget command creates a fresh private control directory and uses independent worker processes to launch inert child commands. Its SQLite ledger admits four acting and four editor starts, counts failures and timeouts, and enforces one active lease and the aggregate deadline. A crash that leaves an uncertain active lease blocks further starts. The ledger belongs to the trusted launcher and must remain outside model-visible paths.

The credential probe runs the real Codex Linux sandbox under the unprivileged WSL user. It uses an empty environment, a temporary Codex home and dummy files in both actor-shaped and editor-shaped layouts. The profile gives the workspace read/write access, grants minimal system reads, explicitly denies the credential, control and held-out directories, and disables shell network access. Both the direct and nested bubblewrap variants passed. [Codex permission profiles](https://developers.openai.com/codex/permissions)

The actor image failed to create a nested user namespace under its locked-down Docker policy. Preparation now exports `case/run.wsl.plan.yaml` as a schema-checked option using native mandatory bubblewrap and an egress allowlist. The prepared variants remain behind the live-launch capability error. Actual Hermit worker entry points still need to charge the shared ledger before the CLI starts, and use the permission profile in place of stock sandbox and hook-trust arguments. Verify both effective launchers with dummy files before configuring real Linux ChatGPT login and requesting training approval.

## Verify the actual Hermit launcher paths

```powershell
python aethel.py --json hermit guard-check
```

The guard check runs Hermit's actual native acting worker and the actual Harness² Codex editor channel under WSL. Each invokes its configured executable from a read-only bundle containing the probe shim, its role socket and the pinned Codex release. A trusted supervisor owns the SQLite ledger outside all worker mounts. The role socket permits only admission and completion. Each dry launcher validates the pinned stock arguments, drops the stock workspace trust override and legacy sandbox mode, and runs a model-free command through the protected Codex permission profile. The tool subprocess cannot access its role's admission socket, the synthetic credential or the held-out file. Codex also accepts the generated protected `exec` arguments when invoked with `--help`. No model session starts.

The guard check runs offline. The parse check does not verify an authenticated model turn. The approved pilot also requires the effective profile and native egress probes, a verified Linux login and a matching authenticated preflight.

The native probe uses the pinned offline Linux image's Python 3.12 package inventory. The following one-time export rebuilds its ignored local runtime archive if required. Confirm `python aethel.py hermit status` reports an available pinned image first.

```powershell
$dest = Join-Path $PWD '.aethel/native-hermit'
New-Item -ItemType Directory -Force -Path $dest | Out-Null
docker run --rm --pull never --network none --read-only --cap-drop ALL `
  --security-opt no-new-privileges --mount "type=bind,source=$dest,target=/out" `
  --entrypoint /bin/tar aethel-hermit:8281dae `
  -cf /out/native-runtime.tar -C / usr/local/lib/python3.12/site-packages opt/hermit/hermit
```

The WSL probe requires the official staged Codex Linux executable and its sibling `codex-resources/bwrap` from the same npm release. It extracts the trusted runtime into a disposable WSL directory and creates a temporary home, so it does not use the Windows or Linux login.

## Check the authenticated launch prerequisites

```powershell
python aethel.py hermit exec-check
python aethel.py hermit network-check --native
python aethel.py hermit auth-check --linux-user aethel
python aethel.py --json evolve --plan
```

The exec check runs both real Hermit roles with no model egress. Codex's local control plane resolves the same permission options used by the candidate exec command. An actual Codex local command checks those default permissions. It can read and write the workspace, while the profile blocks the dummy credential, held-out file, role socket and host loopback. Real exec starts with an empty login home and exits at the authentication gate before a model turn.

The native network check enables Hermit's scoped proxy in both role layouts. The proxy whitelist is chatgpt.com and auth.openai.com. The probe avoids the permitted hosts, verifies that the role has no default IPv4 route, and verifies that the proxy denies CONNECT for an unlisted hostname and host loopback.

The plan prints the exact fixture and runner fingerprints with a one-task maximum of four acting and four editor sessions, concurrency one, k=1 and a 720-second aggregate deadline. A printed digest is a proposal for approval. The live launcher requires matching role probe evidence, a no-credential Trainer rehearsal, an authenticated preflight and explicit execution approval.

## Approve the verified one-task pilot

The user-supplied plan digest is the explicit training authorization. Aethel checks that the same Linux account passed Hermit's authenticated no-probe check and that both native role probes match the digest. The authenticated runner uses the official Hermit Trainer and Harness² method. Protected model tools require the Codex permission profile. The model process uses the native Hermit proxy and the two ChatGPT subscription hosts. The task worker and editor share a persistent ledger with a one-at-a-time admission queue.

```powershell
python aethel.py --json evolve --plan
python aethel.py --json evolve --preview
python aethel.py --json evolve --rehearse
python aethel.py --json evolve --preflight --linux-user aethel
python aethel.py --json evolve --approve-plan APPROVED_SHA256 --linux-user aethel
```

The last command spends subscription sessions. Review the current digest and approve it explicitly before invoking it. Up to four acting and four editor starts fit within the 720-second deadline. The run is single-use for that digest. The native report records admissions, which include failed starts, and points to the protected run directory. The private run directory keeps the ledger, trainer log and selected upstream reports. Temporary role workspaces use a separate private directory under `/var/tmp`. The rehearsal checks that the real Trainer and Harness² method reach the guarded editor and acting processes with model egress closed. The rehearsal does not score a model response. Deployment requires separate approval.

The pilot fixes the upstream scaffold and admits only instruction and skill Markdown edits. It rejects arbitrary scripts, hook definitions, altered scaffold, links and special files before an acting worker runs that candidate. This narrows the editable surface of the first experiment while retaining the actual Harness² proposal, probe, composition and reflection method.
