Property Scout 2.2 adds persistent evidence for explicit bounded functional checks.

- Use `run --checks` to retain CTL* and recoverability observations plus bounded mapped client histories, with the selected model, specification and checker identities and repeat results.
- Inspect the new observations in campaign history, export and HTML reports. All supplemental results require human review. The existing requirement and qualification gates remain separate.
- Reproduce three local functional assurance examples covering scheduling, a pausable FIFO queue and a two-client document register.
- Compare the new workflow with a competent checkpointed manual control. Both workflows matched 9/9 dispositions per trial across three paired trials. The manual control ran faster on this small bounded comparison. Human review and authoring time and AI costs were not measured.

The portable wheel remains dependency-free and native observations require pinned Stateright Frontends v0.4.0. Back up your database before [upgrading](https://github.com/ANRGUSC/property-scout/blob/v2.2.0/docs/maintenance.md). Read the [release assessment](https://github.com/ANRGUSC/property-scout/blob/v2.2.0/docs/release.md) and [worked examples](https://github.com/ANRGUSC/property-scout/blob/v2.2.0/docs/v22-adoption.md). The attached JSON reports cover the new examples and paired comparison. Earlier benchmark data remain separately labeled.
