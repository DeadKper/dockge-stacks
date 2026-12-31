# patterns

| Page | Type | Tags | Summary | Updated |
|------|------|------|---------|---------|
| [octo-fiesta-image: A/B builds at historical refs + rebasing patches onto upstream drift](../patterns/octo-fiesta-image-ab-builds-and-patch-rebasing.md) | pattern | octo-fiesta ci patching a-b-testing upstream-drift | How to build a historical octo-fiesta patch set for A/B testing (workflow_dispatch ref + upstream_ref, `fork-<sha>` tag only) and how to rebase a patch when upstream drift breaks the daily build. Digest-record step always 403s — read digests from build logs. | 2026-12-31 |
| [Patch isolation: feature class + small wiring (octo-fiesta patches)](../patterns/patch-isolation-feature-class-plus-wiring.md) | pattern | octo-fiesta patches testing convention | User convention for octo-fiesta patches — a new self-contained class/module carries the feature logic and upstream code gets only small wiring hooks, so debugging splits into wiring vs feature. | 2026-12-30 |
