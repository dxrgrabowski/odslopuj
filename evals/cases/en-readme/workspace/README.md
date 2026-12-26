# Feature Flags

A small internal TypeScript library for evaluating feature flags. Flags are defined in a YAML file in your repository, reloaded automatically every minute, and can be enabled for a percentage of users.

## Features

- Flags defined in a version-controlled YAML file
- Automatic reload every 60 seconds, with no restart or redeploy needed
- Percentage rollouts with stable per-user bucketing
- Fully typed API

## Installation

```bash
npm install @your-org/feature-flags
```

> Replace the package name with the one published in your internal registry.

## Quick start

1. Create a flag file in your repository, e.g. `flags.yaml`:

```yaml
flags:
  new-checkout:
    enabled: true
    rollout: 25        # percent of users, 0-100

  dark-mode:
    enabled: true      # no rollout = on for everyone

  legacy-export:
    enabled: false
```

2. Initialise the client and evaluate flags:

```ts
import { FeatureFlags } from "@your-org/feature-flags";

const flags = await FeatureFlags.create({
  file: "./flags.yaml",
});

if (flags.isEnabled("new-checkout", { userId: "user-123" })) {
  // new checkout flow
}

// On shutdown
flags.close();
```

## Flag file format

| Field     | Type    | Required | Description                                                                 |
|-----------|---------|----------|-----------------------------------------------------------------------------|
| `enabled` | boolean | yes      | Master switch. If `false`, the flag is off for everyone.                    |
| `rollout` | number  | no       | Percentage of users (0-100) for whom the flag is on. Defaults to `100`.     |

Flag names are case-sensitive. Unknown fields are ignored.

## How percentage rollouts work

For each evaluation, the library hashes the flag name together with the user ID and maps the result to a bucket from 0 to 99. The flag is on if the bucket is lower than `rollout`.

This means:

- **Stable:** the same user always gets the same result for a given flag and rollout value.
- **Incremental:** raising `rollout` from 10 to 25 keeps the original 10% enabled and adds more users.
- **Independent:** different flags bucket users differently, so the same users are not always first in every rollout.

A `userId` is required when `rollout` is below 100. If it is missing, the flag evaluates to `false`.

## Reloading

The flag file is re-read every 60 seconds. To change a flag, edit the YAML file and deploy it so it reaches the running service's filesystem (for example via a mounted ConfigMap or volume).

- If a reload fails (file missing, invalid YAML, schema error), the **last valid configuration is kept** and the error is logged.
- Changes take effect within about a minute, not instantly.
- Evaluations are synchronous and in-memory, so they never block on disk reads.

## API

### `FeatureFlags.create(options): Promise<FeatureFlags>`

Loads the file once and starts the reload timer. Rejects if the initial load fails.

| Option             | Type                       | Default | Description                         |
|--------------------|----------------------------|---------|-------------------------------------|
| `file`             | `string`                   | -       | Path to the YAML file.              |
| `onError`          | `(err: Error) => void`     | logs    | Called when a reload fails.         |

### `flags.isEnabled(name, context?): boolean`

Returns whether the flag is on for the given context.

```ts
flags.isEnabled("new-checkout", { userId: "user-123" });
```

- Unknown flags return `false`.
- `context.userId` is a string used for bucketing.

### `flags.close(): void`

Stops the reload timer. Call this on shutdown and in tests to allow the process to exit cleanly.

## Testing

In tests, point the library at a fixture file, or use a temporary YAML file, and call `close()` in teardown:

```ts
afterAll(() => flags.close());
```

Use synthetic user IDs (e.g. `user-1`, `user-2`) in tests rather than real identifiers.

## Best practices

- Keep flags short-lived. Remove the flag and its code path once a rollout reaches 100% and is stable.
- Use descriptive, kebab-case names such as `new-checkout`.
- Do not store secrets or personal data in the flag file.
- Review flag changes in pull requests like any other code change.

## Troubleshooting

| Symptom                              | Likely cause                                                              |
|--------------------------------------|---------------------------------------------------------------------------|
| `create()` rejects on startup        | File path is wrong or the YAML is invalid.                                |
| Flag change not visible              | Less than a minute has passed, or the file was not deployed to the host.  |
| Flag always `false` with a rollout   | `userId` was not passed in the context.                                   |
| Process does not exit in tests       | `close()` was not called.                                                 |

## Contributing

1. Clone the repository and run `npm install`.
2. Run `npm test` before opening a pull request.
3. Update this README when behaviour changes.
