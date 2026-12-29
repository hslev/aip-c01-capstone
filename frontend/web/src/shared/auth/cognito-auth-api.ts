import { Amplify } from "aws-amplify";
import { fetchAuthSession, signInWithRedirect, signOut } from "aws-amplify/auth";
import { cognitoUserPoolsTokenProvider } from "aws-amplify/auth/cognito";
import { CookieStorage } from "aws-amplify/utils";

import type { AppConfig } from "@/shared/config";

import type { AuthApi } from "./auth-api";
import { createReturnPath, isSignInAnswer } from "./return-path";

// The web client's refresh token lasts a day (infra/stacks/foundation), so older
// cookies would hold only dead tokens.
const SESSION_DAYS = 1;

function configureAmplify(
  { userPoolId, userPoolClientId, domain }: AppConfig["cognito"],
  siteRoot: string,
): void {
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
}

function groupsIn(claim: unknown): string[] {
  return Array.isArray(claim) ? claim.filter((group) => typeof group === "string") : [];
}

// Staff sign-in through Cognito managed login: authorization code with PKCE.
// `Amplify.configure` also finishes a sign-in in progress (`?code=` in the URL),
// so create this once, at startup.
export function createCognitoAuthApi(cognito: AppConfig["cognito"], origin: string): AuthApi {
  // Always the site root: Cognito compares callback URLs exactly, without
  // wildcards. The page a sign-in began on is restored from `returnPath`.
  const siteRoot = `${origin}/`;
  const returnPath = createReturnPath({ origin, storage: sessionStorage });
  // Asked before Amplify takes the code out of the address. Only a sign-in moves
  // anybody: a path left by one that was given up doesn't.
  let isSigningIn = isSignInAnswer(new URL(location.href));
  configureAmplify(cognito, siteRoot);

  return {
    currentUser: async () => {
      // Waits for a sign-in in progress and refreshes expired tokens.
      const { tokens } = await fetchAuthSession();
      const claims = tokens?.idToken?.payload;
      if (claims === undefined) {
        return null;
      }
      if (isSigningIn) {
        isSigningIn = false;
        // The router notices, and it isn't on the screen before there is a user.
        history.replaceState(null, "", returnPath.take() ?? "/");
      }
      const name = claims["name"] ?? claims["cognito:username"];
      return {
        displayName: typeof name === "string" ? name : "Signed in",
        groups: groupsIn(claims["cognito:groups"]),
      };
    },
    // The ID token, not the access token: the APIs' authorizers accept no other.
    // Both carry the role, but only this one has an `aud` and the user's Region.
    idToken: async () => {
      const { tokens } = await fetchAuthSession();
      return tokens?.idToken?.toString() ?? null;
    },
    signIn: () => {
      returnPath.remember(new URL(location.href));
      return signInWithRedirect();
    },
    signOut: () => signOut(),
  };
}
