# Project instructions

The project converts scene intent, editable composition cards, and reviewed character facts into reusable prompts. Read the README and docs/ARCHITECTURE.md before changing public interfaces. Run the unit tests after changes to model cancellation, setup, schemas, or ComfyUI integration.

Keep runtime files outside the repository, including logs, user prompts, settings, keys, checkpoints, user photos and private plugins. Treat prompts as data. Keep the workbench and local service connectors on loopback, and require an explicit user choice for an HTTPS model provider. Preserve per-task cancellation, download opt-in, known checksums, optional ComfyUI setup, and [CHARACTER] support. Only add assets and examples with permission to redistribute. Update the release allowlist when adding distributable files and inspect media metadata.
