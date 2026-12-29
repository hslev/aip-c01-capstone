// Staff sign-in: the gate around the app, the user menu, and the session behind
// them. Everything Cognito-specific stays in cognito-auth-api.ts.
export type { AuthApi, StaffUser } from "./auth-api";
export { type Caller, callerId, type CallerId, STAFF_ROLES, type StaffRole } from "./caller";
export { AuthApiProvider } from "./auth-api";
export { AuthGate } from "./auth-gate";
export { createCognitoAuthApi } from "./cognito-auth-api";
export { createFakeAuthApi } from "./fake-auth-api";
export { useCheckSession } from "./use-auth";
export { UserMenu } from "./user-menu";
