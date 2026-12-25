import { Dialog } from "@/shared/ui/dialog";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/shared/ui/tabs";

import type { ClaimSummary } from "../hooks/use-claims";
import { ClaimDetailsForm } from "./claim-details-form";
import { UploadDocument, type UploadDocumentProps } from "./upload-document";

export type NewClaimDialogProps = UploadDocumentProps & {
  onClose: () => void;
  onOpened: (claim: ClaimSummary) => void;
};

// The ways to open a Claim, one per tab.
export function NewClaimDialog({ onClose, onOpened, ...upload }: NewClaimDialogProps) {
  return (
    <Dialog title="New Claim" onClose={onClose}>
      <Tabs defaultValue="details">
        <TabsList>
          <TabsTrigger value="details">From details</TabsTrigger>
          <TabsTrigger value="document">Upload a Proof of Loss</TabsTrigger>
        </TabsList>
        <TabsContent value="details" className="pt-2">
          <ClaimDetailsForm onOpened={onOpened} />
        </TabsContent>
        <TabsContent value="document" className="pt-2">
          <UploadDocument {...upload} />
        </TabsContent>
      </Tabs>
    </Dialog>
  );
}
