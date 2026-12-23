import { useCallback, useState, type ReactNode } from "react";
import { ConfirmContext, type ConfirmRequest } from "@/hooks/useConfirm";
import { Dialog } from "./Dialog";

/** Renders the question asked through useConfirm() as an in-page dialog. */
export function ConfirmProvider({ children }: { children: ReactNode }) {
  const [pending, setPending] = useState<{ request: ConfirmRequest; resolve: (ok: boolean) => void } | null>(null);
  const confirm = useCallback(
    (request: ConfirmRequest) => new Promise<boolean>((resolve) => setPending({ request, resolve })),
    [],
  );
  const answer = (ok: boolean) => {
    pending?.resolve(ok);
    setPending(null);
  };
  return (
    <ConfirmContext.Provider value={confirm}>
      {children}
      {pending && (
        <Dialog labelledBy="confirm-title" className="confirm" onClose={() => answer(false)}>
          <h2 id="confirm-title">{pending.request.title}</h2>
          <p>{pending.request.body}</p>
          <div className="dialog-actions">
            <button className="btn" data-autofocus onClick={() => answer(false)}>
              Cancel
            </button>
            <button className={`btn ${pending.request.danger ? "btn-danger" : "btn-primary"}`} onClick={() => answer(true)}>
              {pending.request.action}
            </button>
          </div>
        </Dialog>
      )}
    </ConfirmContext.Provider>
  );
}
