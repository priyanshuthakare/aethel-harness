import type { EnvironmentRegistry } from "@t3tools/client-runtime/connection";
import * as Effect from "effect/Effect";
import type { HttpClient } from "effect/http";
import { AtomRegistry } from "effect/reactivity";

import { connectionAtomRuntime } from "~/connection/runtime";
import { appAtomRegistry } from "~/rpc/atomRegistry";

/** Relay (DPoP) environments need services from the connection atom runtime. */
export function inEnvironmentHarnessRuntime<A, E>(
  effect: Effect.Effect<A, E, EnvironmentRegistry.EnvironmentRegistry | HttpClient.HttpClient>,
) {
  return AtomRegistry.getResult(appAtomRegistry, connectionAtomRuntime).pipe(
    Effect.flatMap((context) => Effect.provide(effect, context)),
  );
}

export function runEnvironmentHarness<A, E>(
  effect: Effect.Effect<A, E, EnvironmentRegistry.EnvironmentRegistry | HttpClient.HttpClient>,
  options?: Effect.RunOptions,
): Promise<A> {
  return Effect.runPromise(inEnvironmentHarnessRuntime(effect), options);
}