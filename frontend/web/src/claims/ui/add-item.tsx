import { cn } from "cn";
import { Plus } from "lucide-react";
import { type RefObject, type SubmitEvent, useId, useRef, useState } from "react";

import { Button } from "@/shared/ui/button";
import { Input } from "@/shared/ui/input";
import { Label } from "@/shared/ui/label";

import {
  type DamagedItem,
  type ItemField,
  MOST_ITEMS,
  parseNewItem,
  type SettlementView,
  type TypedItem,
  useLeaveWarning,
} from "../hooks/use-settlement";
import { ITEM_HELP, LOCATION_NAMES } from "./settlement-text";
import { SheetSelect, takeFocus, useHelp, useOwnEscape } from "./sheet-field";
import { UndoNotice } from "./undo-notice";

const BLANK: TypedItem = {
  description: "",
  condition_note: "",
  location: "",
  replacement_cost_cents: "",
  age_years: "",
};

function isBlank(typed: TypedItem): boolean {
  return Object.values(typed).every((text) => text.trim() === "");
}

type ItemFieldLook = {
  readonly name: ItemField;
  readonly label: string;
  readonly hint: string;
  readonly className?: string;
  readonly inputMode?: "decimal" | "numeric";
  readonly placeholder?: string;
};

const FIELDS: readonly ItemFieldLook[] = [
  {
    name: "description",
    label: "What was damaged",
    hint: 'One thing, with how many or how much: "Drywall, 620 sq ft".',
    className: "sm:col-span-2",
  },
  {
    name: "condition_note",
    label: "Condition before the flood (optional)",
    hint: "Worn or damaged already? It can raise the depreciation.",
    className: "sm:col-span-2",
  },
  {
    name: "location",
    label: "Where it was",
    hint: "Decides much of what the Policy covers.",
    className: "sm:col-span-2 lg:col-span-1",
  },
  {
    name: "replacement_cost_cents",
    label: "New cost",
    hint: "What it costs to replace today.",
    inputMode: "decimal",
    placeholder: "$",
  },
  {
    name: "age_years",
    label: "Age in years (optional)",
    hint: "Leave blank if nobody knows.",
    inputMode: "numeric",
  },
];

function Field({
  look: { name, label, hint, className, ...look },
  value,
  onType,
  isInvalid,
  takesFocus,
}: {
  look: ItemFieldLook;
  value: string;
  onType: (field: ItemField, text: string) => void;
  isInvalid: boolean;
  takesFocus: boolean;
}) {
  const id = useId();
  const hintId = `${id}-hint`;
  const { control, message } = useHelp(ITEM_HELP[name], isInvalid);
  const props = {
    id,
    name,
    value,
    className: "h-8 bg-background",
    "aria-invalid": isInvalid,
    "aria-describedby": control["aria-describedby"] ?? hintId,
    onChange: (event: { currentTarget: { value: string } }) => {
      onType(name, event.currentTarget.value);
    },
  };
  return (
    <div className={cn("flex flex-col gap-1.5", className)}>
      <Label htmlFor={id}>{label}</Label>
      {name === "location" ? (
        // It starts blank: a guess could change what the Policy covers.
        <SheetSelect names={LOCATION_NAMES} blank="Choose where it was" {...props} />
      ) : (
        <Input ref={takesFocus ? takeFocus : undefined} autoComplete="off" {...look} {...props} />
      )}
      {message || (
        <p id={hintId} className="text-xs text-muted-foreground">
          {hint}
        </p>
      )}
    </div>
  );
}

// Puts the cursor where the first correction is needed.
function focusField(form: HTMLFormElement | null, name: ItemField | undefined): void {
  const control = name === undefined ? null : form?.elements.namedItem(name);
  if (control instanceof HTMLElement) {
    control.focus();
  }
}

type FormProps = {
  typed: TypedItem;
  onType: (field: ItemField, text: string) => void;
  takesFocus: boolean;
  canAddMore: boolean;
  onAdd: (item: DamagedItem, isMore: boolean) => void;
  onClose: () => void;
};

function useItemForm({ typed, onAdd, onClose }: FormProps) {
  // Checked once somebody tried to add it, and from then on while they correct it.
  const [wasTried, setWasTried] = useState(false);
  const [id] = useState(() => crypto.randomUUID());
  const closeRef = useRef<HTMLButtonElement>(null);
  const parsed = parseNewItem(id, typed);
  const isUntouched = isBlank(typed);
  const formRef = useOwnEscape<HTMLFormElement>(() => {
    if (isUntouched) {
      onClose();
    } else {
      // One key doesn't drop what was typed. It leads to the button that does.
      closeRef.current?.focus();
    }
  });
  return {
    formRef,
    closeRef,
    isUntouched,
    invalid: wasTried && !parsed.ok ? parsed.invalid : [],
    add: (isMore: boolean): void => {
      if (parsed.ok) {
        onAdd(parsed.item, isMore);
      } else {
        setWasTried(true);
        focusField(formRef.current, parsed.invalid[0]);
      }
    },
  };
}

function FormButtons({
  closeRef,
  isUntouched,
  canAddMore,
  onAddMore,
  onClose,
}: {
  closeRef: RefObject<HTMLButtonElement | null>;
  isUntouched: boolean;
  canAddMore: boolean;
  onAddMore: () => void;
  onClose: () => void;
}) {
  return (
    <div className="flex flex-wrap items-center justify-end gap-2">
      <Button ref={closeRef} type="button" size="sm" variant="outline" onClick={onClose}>
        {isUntouched ? "Close" : "Cancel"}
      </Button>
      {canAddMore && (
        <Button
          type="button"
          size="sm"
          variant="outline"
          disabled={isUntouched}
          onClick={onAddMore}
        >
          Add and start another
        </Button>
      )}
      <Button type="submit" size="sm" disabled={isUntouched}>
        Add item
      </Button>
    </div>
  );
}

function ItemForm(props: FormProps) {
  const { typed, onType, takesFocus, canAddMore, onClose } = props;
  const { formRef, closeRef, isUntouched, invalid, add } = useItemForm(props);
  return (
    // noValidate: the browser's own bubbles would hide the messages at the fields.
    <form
      ref={formRef}
      noValidate
      aria-label="Add an item"
      className="flex flex-col gap-4 rounded-md border bg-muted/40 p-4 text-sm"
      onSubmit={(event: SubmitEvent<HTMLFormElement>) => {
        event.preventDefault();
        add(false);
      }}
    >
      <div className="grid gap-x-6 gap-y-4 sm:grid-cols-2 lg:grid-cols-4">
        {FIELDS.map((look, index) => (
          <Field
            key={look.name}
            look={look}
            value={typed[look.name]}
            onType={onType}
            isInvalid={invalid.includes(look.name)}
            takesFocus={takesFocus && index === 0}
          />
        ))}
      </div>
      <FormButtons
        closeRef={closeRef}
        isUntouched={isUntouched}
        canAddMore={canAddMore}
        onAddMore={() => {
          add(true);
        }}
        onClose={onClose}
      />
    </form>
  );
}

function AddButton({
  isFull,
  takesFocus,
  onOpen,
}: {
  isFull: boolean;
  takesFocus: boolean;
  onOpen: () => void;
}) {
  return (
    <div className="flex flex-wrap items-center gap-3 text-sm text-muted-foreground">
      <Button
        ref={takesFocus ? takeFocus : undefined}
        size="sm"
        variant="ghost"
        disabled={isFull}
        onClick={onOpen}
      >
        <Plus aria-hidden /> Add an item
      </Button>
      {isFull && `${MOST_ITEMS} items is the most.`}
    </div>
  );
}

type Form = { readonly isOpen: boolean; readonly typed: TypedItem };

// The last thing that happened to a new item, with what takes it back.
type Notice =
  | { readonly kind: "added"; readonly item: DamagedItem }
  | { readonly kind: "discarded"; readonly typed: TypedItem };

function noticeText(notice: Notice): string {
  return notice.kind === "added"
    ? `"${notice.item.description}" added.`
    : "Your new item was discarded.";
}

// Nothing typed here is part of the sheet until it is added.
function useAdding({ addItem, removeItem }: SettlementView, count: number) {
  // An empty sheet has nothing else to do.
  const [{ isOpen, typed }, setForm] = useState<Form>({ isOpen: count === 0, typed: BLANK });
  const [notice, setNotice] = useState<Notice | null>(null);
  // Counts the forms opened and closed here. The first may be there from the start, and
  // only one that somebody asked for takes the focus.
  const [round, setRound] = useState(0);
  useLeaveWarning(!isBlank(typed));
  const show = (form: Form, said: Notice | null): void => {
    setForm(form);
    setNotice(said);
    setRound(round + 1);
  };
  return {
    isOpen,
    typed,
    notice,
    round,
    type: (field: ItemField, text: string) => {
      setForm({ isOpen, typed: { ...typed, [field]: text } });
    },
    open: () => {
      show({ isOpen: true, typed: BLANK }, null);
    },
    close: () => {
      show({ isOpen: false, typed: BLANK }, isBlank(typed) ? null : { kind: "discarded", typed });
    },
    add: (item: DamagedItem, isMore: boolean) => {
      addItem(count, item);
      show({ isOpen: isMore, typed: BLANK }, { kind: "added", item });
    },
    undo: (last: Notice) => {
      if (last.kind === "discarded") {
        show({ isOpen: true, typed: last.typed }, null);
      } else {
        removeItem(last.item.id);
        setNotice(null);
      }
    },
  };
}

// Adding to the end of the sheet. Both adding an item and closing the form can be undone.
export function AddItem({
  settlement,
  count,
  onStart,
}: {
  settlement: SettlementView;
  count: number;
  onStart: () => void;
}) {
  const adding = useAdding(settlement, count);
  const { isOpen, typed, notice, round } = adding;
  const areaRef = useRef<HTMLDivElement>(null);
  const isFull = count >= MOST_ITEMS;
  return (
    <div ref={areaRef} className="flex flex-col gap-2">
      {isOpen && !isFull ? (
        <ItemForm
          key={round}
          typed={typed}
          onType={adding.type}
          takesFocus={round > 0}
          canAddMore={count + 1 < MOST_ITEMS}
          onAdd={adding.add}
          onClose={adding.close}
        />
      ) : (
        <AddButton
          key={round}
          isFull={isFull}
          takesFocus={round > 0}
          onOpen={() => {
            onStart();
            adding.open();
          }}
        />
      )}
      {notice !== null && (
        <UndoNotice
          text={noticeText(notice)}
          onUndo={() => {
            adding.undo(notice);
            // The button that had the focus goes, so it moves to what comes first here.
            areaRef.current?.querySelector<HTMLElement>("input, button")?.focus();
          }}
        />
      )}
    </div>
  );
}
