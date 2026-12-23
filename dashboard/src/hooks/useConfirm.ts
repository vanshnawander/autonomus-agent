import { createContext, useContext } from "react";

export interface ConfirmRequest {
  title: string;
  body: string;
  /** Label of the button that goes ahead. */
  action: string;
  danger?: boolean;
}

export const ConfirmContext = createContext<(request: ConfirmRequest) => Promise<boolean>>(async () => false);

/** Ask before a consequential action: `if (await confirm({...})) …`. */
export function useConfirm() {
  return useContext(ConfirmContext);
}
