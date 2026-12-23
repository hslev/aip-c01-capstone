// Before any schema is built, in whichever chunk this module lands: see zod-setup.ts.
import "@/zod-setup";
import { ChevronDown } from "lucide-react";
import { Accordion } from "radix-ui";
import { z } from "zod";

import { useDevSetting } from "./dev-setting";
import { PANEL_SETTINGS_ID, type DevTool } from "./dev-tool";

const ExpandedSectionsSchema = z.array(z.string());

// One accordion section per tool, in list order; several can be open at once.
// Which sections are expanded is a Dev Setting, so it survives a reload; until
// one is stored, the tools marked defaultOpen are.
export function DevPanelSections({ tools }: { tools: readonly DevTool[] }) {
  const [expanded, setExpanded] = useDevSetting({
    toolId: PANEL_SETTINGS_ID,
    key: "expanded-sections",
    schema: ExpandedSectionsSchema,
    defaultValue: tools.filter((tool) => tool.defaultOpen === true).map((tool) => tool.id),
  });
  return (
    <Accordion.Root type="multiple" value={expanded} onValueChange={setExpanded}>
      {tools.map((tool) => (
        <Accordion.Item key={tool.id} value={tool.id} className="border-b last:border-b-0">
          <Accordion.Header className="flex">
            <Accordion.Trigger className="flex flex-1 items-center gap-2 px-4 py-2.5 text-left text-sm font-medium transition-all outline-none hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring/50 [&[data-state=open]>svg:last-child]:rotate-180">
              <tool.icon className="size-4 shrink-0" aria-hidden />
              <span className="flex-1">{tool.title}</span>
              <ChevronDown
                className="pointer-events-none size-4 shrink-0 text-muted-foreground transition-transform duration-200"
                aria-hidden
              />
            </Accordion.Trigger>
          </Accordion.Header>
          <Accordion.Content className="overflow-hidden text-sm data-[state=closed]:animate-accordion-up data-[state=open]:animate-accordion-down">
            <div className="px-4 pb-3">
              <tool.Body />
            </div>
          </Accordion.Content>
        </Accordion.Item>
      ))}
    </Accordion.Root>
  );
}
