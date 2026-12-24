import type { AppConfig } from "@/shared/config";

// One well-formed runtime config for tests; each test overrides only the
// fields its behaviour depends on, so the rest can't hide what it checks.
export function testConfig(overrides: Partial<AppConfig> = {}): AppConfig {
  return {
    environment: "local",
    apiUrl: "https://api.example.com",
    liveUrl: "wss://api.example.com/ws",
    cognito: {
      userPoolId: "eu-central-1_example",
      userPoolClientId: "example-client-id",
      domain: "auth.example.com",
    },
    ...overrides,
  };
}
