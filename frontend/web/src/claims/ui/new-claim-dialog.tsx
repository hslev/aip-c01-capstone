import { Dialog } from "@/shared/ui/dialog";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/shared/ui/tabs";

import type { ClaimSummary } from "../hooks/use-claims";
import { ClaimDetailsForm } from "./claim-details-form";

export type NewClaimDialogProps = {
  onClose: () => void;
  onOpened: (claim: ClaimSummary) => void;
};

// The ways to open a Claim, one per tab. Uploading a Proof of Loss will be the
// other one.
export function NewClaimDialog({ onClose, onOpened }: NewClaimDialogProps) {
  return (
    <Dialog title="New Claim" onClose={onClose}>
      <Tabs defaultValue="details">
        <TabsList>
          <TabsTrigger value="details">From details</TabsTrigger>
        </TabsList>
        <TabsContent value="details" className="pt-2">
          <ClaimDetailsForm onOpened={onOpened} />
        </TabsContent>
      </Tabs>
    </Dialog>
  );
}
