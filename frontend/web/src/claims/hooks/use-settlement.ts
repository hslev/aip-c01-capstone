import {
  type QueryClient,
  useMutation,
  useMutationState,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { useState } from "react";

import { ApiError, failureOf } from "@/shared/api";

import { type ClaimDetail, type ClaimId, type ClaimsApi, useClaimsApi } from "../api/claims-api";
import type {
  DamagedItem,
  ItemField,
  Settlement,
  SettlementFacts,
  SheetContents,
} from "../api/settlement";
import { useLeaveWarning } from "../state/leave-warning";
import { CLAIMS_QUERY_KEY } from "./use-claims";

export {
  type DamagedItem,
  type FactName,
  GAP_FACTS,
  type GapFact,
  type ItemField,
  ITEM_LOCATIONS,
  type ItemLocation,
  MOST_ITEMS,
  type SettlementFacts,
  type SettlementWarning,
} from "../api/settlement";
export { parseFact, parseItemField, parseNewItem, type TypedItem } from "../api/settlement-input";
export { useLeaveWarning } from "../state/leave-warning";

// One change to a sheet. It says what is different and not how the whole sheet looks, so
// it can be made again on a newer one, and making it twice is the same as making it once.
type SheetEdit = (contents: SheetContents) => SheetContents;

function addAt(index: number, item: DamagedItem): SheetEdit {
  return (contents) =>
    contents.items.some(({ id }) => id === item.id)
      ? contents
      : { ...contents, items: contents.items.toSpliced(index, 0, item) };
}

function withoutItem(id: string): SheetEdit {
  return (contents) => ({ ...contents, items: contents.items.filter((item) => item.id !== id) });
}

function changeItem(id: string, change: Partial<DamagedItem>): SheetEdit {
  return (contents) => ({
    ...contents,
    items: contents.items.map((item) => (item.id === id ? { ...item, ...change } : item)),
  });
}

function changeFacts(change: Partial<SettlementFacts>): SheetEdit {
  return (contents) => ({ ...contents, facts: { ...contents.facts, ...change } });
}

function applyAll(contents: SheetContents, edits: readonly SheetEdit[]): SheetContents {
  return edits.reduce((edited, edit) => edit(edited), contents);
}

// Below the Claims' own key, so news about a Claim asks for its settlement again too.
function settlementKey(id: ClaimId) {
  return [...CLAIMS_QUERY_KEY, "settlement", id] as const;
}

function editsKey(id: ClaimId) {
  return ["settlement-edits", id] as const;
}

type Edits = { readonly mutationKey: ReturnType<typeof editsKey> };

// The cache of mutations holds variables of any type; those under `editsKey` are edits.
function isEdit(variables: unknown): variables is SheetEdit {
  return typeof variables === "function";
}

// Every edit the server hasn't confirmed: waiting, on its way, or failed.
function unsaved({ mutationKey }: Edits) {
  return {
    mutationKey,
    predicate: ({ state }: { state: { status: string } }) => state.status !== "success",
  };
}

type Saved = { readonly settlement: Settlement; readonly wasStale: boolean };

// Sends the sheet as it was last seen with every unsaved edit on it, so an edit that failed
// goes along with the next one. If somebody else changed the sheet meanwhile, the edits are
// made again on theirs: only a value that both changed is overwritten.
async function saveSheet(client: QueryClient, api: ClaimsApi, id: ClaimId): Promise<Saved> {
  const edits = client
    .getMutationCache()
    .findAll(unsaved({ mutationKey: editsKey(id) }))
    .map(({ state }): unknown => state.variables)
    .filter(isEdit);
  const send = async ({ sheet }: Settlement) =>
    api.replaceSettlementSheet(id, {
      ...applyAll({ items: sheet.items, facts: sheet.facts }, edits),
      revision: sheet.revision,
    });
  const seen = client.getQueryData<Settlement>(settlementKey(id)) ?? (await api.getSettlement(id));
  try {
    return { settlement: await send(seen), wasStale: false };
  } catch (error) {
    if (failureOf(error).kind !== "Conflict") {
      throw error;
    }
  }
  // A second Conflict is most likely a Claim that isn't Reviewed any more.
  return { settlement: await send(await api.getSettlement(id)), wasStale: true };
}

// Where the server found something wrong, as paths into the sheet.
function refusedPaths(error: unknown): readonly string[] {
  return error instanceof ApiError && error.failure.kind === "InvalidInput"
    ? error.failure.errors.map(({ path }) => path)
    : [];
}

// What became of the edits that the server hasn't confirmed. From TanStack Query's cache,
// which still knows when somebody comes back to the page.
function useUnsaved(id: ClaimId) {
  const waiting = useMutationState({
    filters: unsaved({ mutationKey: editsKey(id) }),
    select: ({ state: { variables, status, error, failureCount } }) => ({
      variables,
      isPending: status === "pending",
      error,
      failureCount,
    }),
  });
  const pending = waiting.filter(({ isPending }) => isPending);
  const failed = pending.length === 0 ? waiting.at(-1) : undefined;
  return {
    edits: waiting.map(({ variables }) => variables).filter(isEdit),
    failure: failed === undefined ? null : failureOf(failed.error),
    refused: refusedPaths(failed?.error),
    isSaving: pending.length > 0,
    // Failed at least once and trying again by itself.
    isWaiting: pending.some(({ failureCount }) => failureCount > 0),
  };
}

// Saves each edit as soon as it is made, one after the other, also after the page that made
// it is gone. TanStack Query keeps the unsaved ones, so there is no second store for them.
function useSheetEdits(id: ClaimId) {
  const api = useClaimsApi();
  const client = useQueryClient();
  const [wasStale, setWasStale] = useState(false);
  const mutationKey = editsKey(id);
  const mutation = useMutation({
    mutationKey,
    // One at a time: each needs the revision that the one before it made.
    scope: { id: mutationKey.join(" ") },
    // A failed edit waits for the next try, however long that takes.
    gcTime: Infinity,
    mutationFn: async (_edit: SheetEdit) => saveSheet(client, api, id),
    onSuccess: async (saved) => {
      // An answer still on its way may be older than this one.
      await client.cancelQueries({ queryKey: settlementKey(id) });
      client.setQueryData(settlementKey(id), saved.settlement);
      if (saved.wasStale) {
        setWasStale(true);
      }
      // The failed ones went along with this one.
      const cache = client.getMutationCache();
      for (const done of cache.findAll({ mutationKey })) {
        if (done.state.status !== "pending") {
          cache.remove(done);
        }
      }
    },
    onError: (error) => {
      // The Claim says whether its sheet can change at all.
      if (failureOf(error).kind === "Conflict") {
        void client.invalidateQueries({ queryKey: CLAIMS_QUERY_KEY });
      }
    },
  });
  return {
    ...useUnsaved(id),
    make: (edit: SheetEdit) => {
      mutation.mutate(edit);
    },
    wasStale,
  };
}

// The settlement of one Claim: what the server has, with the edits it hasn't confirmed yet.
export function useSettlement({ id, state }: Pick<ClaimDetail, "id" | "state">) {
  const api = useClaimsApi();
  const query = useQuery({
    queryKey: settlementKey(id),
    queryFn: async () => api.getSettlement(id),
  });
  const { edits, make, ...saving } = useSheetEdits(id);
  const isLocked = state !== "reviewed";
  useLeaveWarning(!isLocked && edits.length > 0);
  const contents = query.data?.sheet;
  return {
    // undefined until it has arrived; stays if a later look fails.
    contents: contents && (isLocked ? contents : applyAll(contents, edits)),
    warnings: query.data?.warnings ?? [],
    failure: query.isError ? failureOf(query.error) : null,
    isLoading: query.isPending,
    isWaiting: query.isFetching && query.failureCount > 0,
    isLocked,
    saving: {
      ...saving,
      retry: () => {
        make((unchanged) => unchanged);
      },
    },
    addItem: (index: number, item: DamagedItem) => {
      make(addAt(index, item));
    },
    removeItem: (itemId: string) => {
      make(withoutItem(itemId));
    },
    changeItem: (itemId: string, field: ItemField, value: DamagedItem[ItemField]) => {
      make(changeItem(itemId, { [field]: value }));
    },
    changeFact: (fact: keyof SettlementFacts, value: SettlementFacts[keyof SettlementFacts]) => {
      make(changeFacts({ [fact]: value }));
    },
  };
}

export type SettlementView = ReturnType<typeof useSettlement>;
export type SheetSaving = SettlementView["saving"];
