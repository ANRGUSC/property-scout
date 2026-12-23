# Independent cases for 2.4

The evaluator read the design protocol and the previous capture helper, without inspecting discovery code or rankings. The cases and reference tasks were frozen after two direct endpoint scans and before scoring. Each scan checked that every trigger occurred and every matching edge satisfied its reference at the specified endpoint (source for `pre`, destination for `next`). All 60 references passed on all three configurations. The same named and typed atoms occurred in each configuration of a case. All three graphs per case had distinct digests. During design a trial requirement that touch leaves a regular file failed on directories. The frozen task checks existence.

Use CPython 3.12.16 on Linux with a writable local temporary directory. From the repository root run the following to reproduce the graph digests in A, B, C order.

```sh
python - <<'PY'
import hashlib, json
from evaluation.v24.cases import CASES
for name, build in CASES.items():
    for i in range(3):
        g = build(i)
        if not i:
            print(name, len(g["rows"]))
        data = json.dumps(g, sort_keys=True, separators=(",", ":")).encode()
        print(hashlib.sha256(data).hexdigest())
PY
```

## Bounds and configurations

Each row in a graph represents one history. Capture explores every word through the given depth, restarting from scratch for each prefix. Rows include the empty prefix. Each nonempty prefix contributes one incoming edge labeled with its operation and outcome. Terminal leaves model the bound. No service, concurrency, timing or random input is involved.

| Case | Operations | Depth | Rows per graph | A, B, C and scope |
| --- | ---: | ---: | ---: | --- |
| counter | 4 | 4 | 341 | One stored key starts at −1, 0 or 1. Update, subtract, unary plus and pop test signed counts and missing keys. |
| config | 4 | 4 | 341 | Start with no section, an empty section or a populated section. Add/remove one section and write/delete one option without defaults. |
| mail | 4 | 4 | 341 | Start empty, with a subject or with plain text. Insert/delete the unique subject and compose/clear plain text under the default EmailMessage policy. |
| dependency | 2 | 8 | 511 | One, two or three independent roots precede a single sink. Poll for ready work or complete one issued node in reverse issue order. An empty batch attempts the sink. Outstanding nodes are client observations. |
| filesystem | 4 | 4 | 341 | One isolated path starts absent, as a regular file or as an empty directory. Use mkdir, touch, unlink and rmdir with defaults. No links, external writers or permission changes. |
| decimal | 6 | 3 | 259 | Precision is 1, 2 or 3 digits. Divide 1 by 3, 0, 4 or 8, divide 0 by 0, or clear sticky flags. All traps disabled. |
| chainmap | 5 | 3 | 156 | One key starts absent, in the parent only or shadowed by a local binding. Assign, delete, look up, clear locally or toggle the parent binding. |
| heap | 4 | 4 | 341 | Start empty, with −1 or with both −1 and 1. Push either value, pop or replace the minimum with 1. |
| element | 4 | 4 | 341 | Start with zero, one or two references to the same child. Append/remove that child, set one attribute or clear the root. |
| exits | 4 | 4 | 341 | Start with no resources, red only or red and blue. Enter either tracked context, register a raising callback or close the ExitStack. Resource counts come from context entry and finalization. |

These are bounded client workloads. The tasks describe selected immediate properties under those inputs. They do not establish full API contracts, cover all valid suggestions or establish behavior beyond the depth limit. The implementation version and filesystem behavior can affect observations.

## Frozen inputs

```text
7d50332dec28b4103bd94db20b678f6470d3fc1469636dbe498add8a19e74240  evaluation/v24/cases.py
514663d94764b4228d7ff8889d910f3a681cefef881e7be239fc1c9827f5df2f  evaluation/v24/reference.json
1e899cb3f0a1add3eb58cfd08bba9b3e233ced63c73410aafad6bcb2cef1f8a9  evaluation/v23/capture.py
```

## Graph SHA-256 digests

```text
counter 341
1a34e378dd673414509f91ce3deb80f2ae2f9f4140c8b99560b7322ed3267ba9
b97d319488d1d80df6c9428bca43cb2f16ed571f9219c7bea9865c05a2d1525c
d2aab012b13b76dd4e222d87af6de6c8f6ef9a746637a662b641e4244af55ed5
config 341
2ba3b5d93286606632869ec59b9f0655927967f487223b324cae6ef3108ce4e3
e2c5085bcc080c9548240ea7db676019fd495f4fda3f004afeb3304f143bf3cf
2bf13876e6b4de00d0dbbbd7b141f2f40697d3848fa1ba98d2c99a5edc18ad70
mail 341
77a387755a09ce3594745bff48fa7efbbfd11a8b7288c254e5128d9cdecf473c
a7b571cf51f162d221f1fb733466efc465a7c09ae18424455cb110204de2c760
063ac02afd082348b551ba28480350687eaee0f57e8e2a3d8fb416425470ae28
dependency 511
ff68c53fe72a1cb0f6f1ca22e4f1a0949e6cba3f6263c11d405efb6ed62be8fc
8423a9ebc4bbe509d65f00df71f527c9895141257d12e8d5b1313b7d53737b66
9e215dd97d30eb6c91eb9db7ee6644bc68d5647b86252317d46c9b048e1be9ca
filesystem 341
5a97d2fc2a8d5056fe7a3dc19134cd18b28007bc4d604e5089fcde852fc37f97
960bf64c97e840d76fff3871cc15d5ec8b7410ece1df48b6fc04c8bd94044dda
e7d31698e272f1f0896a6df55c84a23f1ba75ee0689a61556ffb29ed8815d86c
decimal 259
925241aa94dc2a46af1b95b6802a93a19360bcf3980e2a634d9e70c34c9c0e9f
ad04d1e68b6a163357557ddd3e08d5897d266b8921733477d1971e8b53145f18
9caa65e21898893b04df79618b18e7bc1662b4d327ed8570c26ddb0c5df33b9d
chainmap 156
4171777d18f21e621986ce22afd552637fb343e4c764024d15c37588ab12de1e
b568fa3d9b436517ec049637819f76b86068dcc3922a4a3ace77bbf2efec4931
b02b3ef0678b0c6834cf86ec67878fac426e232cf53d61c31bfa8206dbbf0252
heap 341
c0eff131d4a4a8ff4b2b7848ab1861f4f13004b2f255bd91a250317eefc6c5ea
ade47ea5c14cca40464c9bddd904ae21407a6502f692207bc114f05e09a12b88
5032a67e20b2a9946f014ae848f3691bdb1c60eed63c414b671e27822bb8714d
element 341
42d218d902e835328f9ba3df86ce4dca31a803badfc4daf244298820610077ff
046308acf06f110a4e61018b1b86324438116db850529a47406b31e97c1203d5
0dcbb70a0f3f1a940b745a427c93f635b39151c7f6cb5230599aefb99263e2b1
exits 341
1acbef593a0608469a39c73aa53d1796efecc4e044a1da9d62c004347224c4bc
7614fdfe4f6b1e430396a7be66dcf3911d3831bcd200fd91b9a1ed0a39758812
de202e6d48ece6e0dfa135d9f4618e940a30f18641229af83834f70beaf7bb75
```
