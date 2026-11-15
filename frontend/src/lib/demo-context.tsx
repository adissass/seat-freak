import { createContext, useContext, useState } from "react";
import type { ReactNode } from "react";
import type { Event, Listing } from "@/data/events";

export type DemoOrder = { event: Event; listing: Listing; quantity: number };
type DemoState = {
  saved: Set<string>;
  toggleSaved: (id: string) => void;
  order: DemoOrder | null;
  setOrder: (order: DemoOrder) => void;
};
const DemoContext = createContext<DemoState | null>(null);

export function DemoProvider({ children }: { children: ReactNode }) {
  const [saved, setSaved] = useState<Set<string>>(new Set());
  const [order, setOrder] = useState<DemoOrder | null>(null);
  function toggleSaved(id: string) {
    setSaved((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }
  return (
    <DemoContext.Provider value={{ saved, toggleSaved, order, setOrder }}>
      {children}
    </DemoContext.Provider>
  );
}
export function useDemo() {
  const state = useContext(DemoContext);
  if (!state) throw new Error("useDemo must be used inside DemoProvider");
  return state;
}
