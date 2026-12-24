import { Amplify } from "aws-amplify";
import { fetchAuthSession, signInWithRedirect, signOut } from "aws-amplify/auth";
import { cognitoUserPoolsTokenProvider } from "aws-amplify/auth/cognito";
import { CookieStorage } from "aws-amplify/utils";

import type { AppConfig } from "@/shared/config";

import type { AuthApi } from "./auth-api";

// The web client's refresh token lasts a day (infra/stacks/foundation), so older
// cookies would hold only dead tokens.
const SESSION_DAYS = 1;

// Staff sign-in through Cognito managed login: authorization code with PKCE.
// `Amplify.configure` also finishes a sign-in in progress (`?code=` in the URL),
// so create this once, at startup.
export function createCognitoAuthApi(
  { userPoolId, userPoolClientId, domain }: AppConfig["cognito"],
  origin: string,
): AuthApi {
  // Always the site root: Cognito compares callback URLs exactly, without
  // wildcards. After signing in, everyone lands on the start page.
  const siteRoot = `${origin}/`;
  Amplify.configure({
    Auth: {
      Cognito: {
        userPoolId,
        userPoolClientId,
        loginWith: {
          oauth: {
            domain,
            scopes: ["openid", "email", "profile"],
            redirectSignIn: [siteRoot],
            redirectSignOut: [siteRoot],
            responseType: "code",
          },
        },
      },
    },
  });
  // Amplify's default is localStorage. Only the short-lived PKCE verifier and
  // state stay there, never a token.
  cognitoUserPoolsTokenProvider.setKeyValueStorage(
    new CookieStorage({ secure: true, sameSite: "strict", expires: SESSION_DAYS }),
  );

  return {
    currentUser: async () => {
      // Waits for a sign-in in progress and refreshes expired tokens.
      const { tokens } = await fetchAuthSession();
      const claims = tokens?.idToken?.payload;
      if (claims === undefined) {
        return null;
      }
      const name = claims["name"] ?? claims["cognito:username"];
      return { displayName: typeof name === "string" ? name : "Signed in" };
    },
    // The ID token, not the access token: only it carries the role and Region.
    idToken: async () => {
      const { tokens } = await fetchAuthSession();
      return tokens?.idToken?.toString() ?? null;
    },
    signIn: () => signInWithRedirect(),
    signOut: () => signOut(),
  };
}
