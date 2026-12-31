import { cn } from "cn";
import {
  type ComponentProps,
  type KeyboardEvent as ReactKeyboardEvent,
  useEffect,
  useId,
  useRef,
  useState,
} from "react";

import { Input } from "@/shared/ui/input";
import { NativeSelect, NativeSelectOption } from "@/shared/ui/native-select";

import { useLeaveWarning } from "../hooks/use-settlement";

// Puts the cursor on an element as it appears. As a `ref` it runs once, because it is the
// same function on every render.
export function takeFocus(element: HTMLElement | null): void {
  element?.focus();
}

// The words under a field that say what it takes, and what connects the two.
export function useHelp(help: string, isInvalid: boolean) {
  const id = useId();
  return {
    control: {
      "aria-invalid": isInvalid,
      "aria-describedby": isInvalid ? id : undefined,
    },
    message: isInvalid && (
      <p id={id} className="px-1 text-xs text-destructive">
        {help}
      </p>
    ),
  };
}

// Escape on the page itself leaves the Claim. Inside the element this returns a `ref` for,
// it does what `onEscape` does instead, and the page never hears of it.
export function useOwnEscape<T extends HTMLElement>(onEscape: () => void) {
  const ref = useRef<T>(null);
  useEffect(() => {
    const element = ref.current;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.stopPropagation();
        onEscape();
      }
    };
    element?.addEventListener("keydown", onKeyDown);
    return () => {
      element?.removeEventListener("keydown", onKeyDown);
    };
  }, [onEscape]);
  return ref;
}

type Draft = { readonly text: string; readonly isRefused: boolean };

type SheetInputProps = {
  value: string;
  // Says whether it took what was typed.
  onFinish: (typed: string) => boolean;
  help: string;
  // By the server, for the value as it is saved.
  isRefused: boolean;
};

// What is typed stays here until it is finished, by leaving the field or by Enter, and a
// value that can't be accepted stays until it is corrected. So the sheet can change around
// it, by a reload or another tab, without touching it.
function useDraft({ value, onFinish, help, isRefused }: SheetInputProps) {
  const [draft, setDraft] = useState<Draft | null>(null);
  useLeaveWarning(draft !== null);
  const { control, message } = useHelp(help, draft?.isRefused ?? isRefused);

  function finish(): void {
    if (draft !== null) {
      const isTaken = draft.text === value || onFinish(draft.text);
      setDraft(isTaken ? null : { ...draft, isRefused: true });
    }
  }

  return {
    message,
    control: {
      ...control,
      value: draft?.text ?? value,
      onChange: (event: { currentTarget: { value: string } }) => {
        setDraft({ text: event.currentTarget.value, isRefused: draft?.isRefused ?? false });
      },
      onBlur: finish,
      onKeyDown: (event: ReactKeyboardEvent) => {
        // Not the Enter that ends a word in an input method, as for Japanese.
        if (event.key === "Enter" && !event.nativeEvent.isComposing) {
          event.preventDefault();
          finish();
        }
      },
    },
  };
}

// A field that saves by itself.
export function SheetInput({
  value,
  onFinish,
  help,
  isRefused,
  isMultiline = false,
  className,
  ...props
}: SheetInputProps & { isMultiline?: boolean; className?: string } & Pick<
    ComponentProps<"input">,
    "aria-label" | "id" | "inputMode" | "placeholder"
  >) {
  const { control, message } = useDraft({ value, onFinish, help, isRefused });
  return (
    <>
      {isMultiline ? (
        <textarea
          rows={1}
          className={cn(
            "block field-sizing-content w-full resize-none rounded-md border border-input px-3 py-1.5 text-sm outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 aria-invalid:border-destructive",
            className,
          )}
          {...props}
          {...control}
        />
      ) : (
        <Input autoComplete="off" className={cn("h-8", className)} {...props} {...control} />
      )}
      {message}
    </>
  );
}

// A choice is finished as soon as it is made. `blank` names the choice of nothing, where
// there is one.
export function SheetSelect({
  names,
  blank,
  ...props
}: { names: Readonly<Record<string, string>>; blank?: string } & Omit<
  ComponentProps<typeof NativeSelect>,
  "size" | "children"
>) {
  return (
    <NativeSelect size="sm" {...props}>
      {blank !== undefined && <NativeSelectOption value="">{blank}</NativeSelectOption>}
      {Object.entries(names).map(([code, name]) => (
        <NativeSelectOption key={code} value={code}>
          {name}
        </NativeSelectOption>
      ))}
    </NativeSelect>
  );
}
