/** Dialog, ConfirmDialog, DropdownMenu, Tabs, Tooltip, Popover (Radix-based). */
import { useState, type ReactNode } from "react";
import * as D from "@radix-ui/react-dialog";
import * as DM from "@radix-ui/react-dropdown-menu";
import * as T from "@radix-ui/react-tabs";
import * as TT from "@radix-ui/react-tooltip";
import * as P from "@radix-ui/react-popover";
import { X } from "lucide-react";
import { cn } from "@/utils/format";
import { Button, Textarea } from "./core";

export function Dialog({ open, onOpenChange, title, description, children, footer, size = "md" }: {
  open: boolean; onOpenChange: (o: boolean) => void; title: ReactNode; description?: ReactNode; children?: ReactNode; footer?: ReactNode;
  size?: "sm" | "md" | "lg" | "xl";
}) {
  const w = { sm: "max-w-md", md: "max-w-lg", lg: "max-w-2xl", xl: "max-w-4xl" }[size];
  return (
    <D.Root open={open} onOpenChange={onOpenChange}>
      <D.Portal>
        <D.Overlay className="fixed inset-0 z-50 bg-slate-950/50 backdrop-blur-[2px]" />
        <D.Content className={cn("fixed left-1/2 top-1/2 z-50 flex max-h-[90vh] w-[calc(100%-2rem)] -translate-x-1/2 -translate-y-1/2 flex-col rounded-2xl border border-slate-200 bg-white shadow-2xl", w)}>
          <div className="flex items-start justify-between border-b px-5 py-4">
            <div>
              <D.Title className="font-display text-[1.0625rem] font-bold text-slate-900">{title}</D.Title>
              {description ? <D.Description className="mt-1 text-sm text-slate-500">{description}</D.Description> : <D.Description className="sr-only">Dialog</D.Description>}
            </div>
            <D.Close asChild><Button variant="ghost" size="iconSm" aria-label="Close"><X /></Button></D.Close>
          </div>
          <div className="overflow-y-auto px-5 py-4">{children}</div>
          {footer && <div className="flex justify-end gap-2 rounded-b-2xl border-t border-slate-100 bg-slate-50/70 px-5 py-3.5">{footer}</div>}
        </D.Content>
      </D.Portal>
    </D.Root>
  );
}

export function ConfirmDialog({ open, onOpenChange, title, message, confirmLabel = "Confirm", danger, onConfirm, requireReason, reasonLabel = "Reason", loading }: {
  open: boolean; onOpenChange: (o: boolean) => void; title: string; message: ReactNode; confirmLabel?: string; danger?: boolean;
  onConfirm: (reason: string) => void; requireReason?: boolean; reasonLabel?: string; loading?: boolean;
}) {
  const [reason, setReason] = useState("");
  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o) setReason(""); onOpenChange(o); }} title={title} size="sm"
      footer={<>
        <Button variant="secondary" onClick={() => onOpenChange(false)}>Cancel</Button>
        <Button variant={danger ? "danger" : "primary"} loading={loading} disabled={requireReason && reason.trim().length < 5}
          onClick={() => onConfirm(reason)}>{confirmLabel}</Button>
      </>}>
      <div className="space-y-3 text-sm text-slate-600">
        <div>{message}</div>
        {requireReason && (
          <div>
            <label className="mb-1 block text-[0.8125rem] font-medium text-slate-700">{reasonLabel} <span className="text-risk-high">*</span></label>
            <Textarea value={reason} onChange={(e) => setReason(e.target.value)} placeholder="At least 5 characters" />
          </div>
        )}
      </div>
    </Dialog>
  );
}

export const Menu = DM.Root;
export const MenuTrigger = DM.Trigger;
export function MenuContent({ children, align = "end" }: { children: ReactNode; align?: "start" | "end" }) {
  return (
    <DM.Portal>
      <DM.Content align={align} sideOffset={6} className="z-50 min-w-[200px] rounded-xl border border-slate-200 bg-white p-1.5 shadow-lift">{children}</DM.Content>
    </DM.Portal>
  );
}
export function MenuItem({ children, onSelect, danger, disabled }: { children: ReactNode; onSelect?: () => void; danger?: boolean; disabled?: boolean }) {
  return (
    <DM.Item disabled={disabled} onSelect={onSelect}
      className={cn("flex cursor-pointer select-none items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm text-slate-700 outline-none data-[disabled]:cursor-not-allowed data-[disabled]:opacity-40 data-[highlighted]:bg-slate-100 [&_svg]:size-4",
        danger ? "text-red-600" : "text-slate-700")}>{children}</DM.Item>
  );
}
export const MenuSeparator = () => <DM.Separator className="my-1 h-px bg-slate-100" />;
export const MenuLabel = ({ children }: { children: ReactNode }) => <DM.Label className="px-2.5 py-1.5 text-xs font-medium text-slate-500">{children}</DM.Label>;

export function Tabs({ value, onValueChange, tabs, children, className }: {
  value: string; onValueChange: (v: string) => void; tabs: { value: string; label: ReactNode; count?: number }[]; children: ReactNode; className?: string;
}) {
  return (
    <T.Root value={value} onValueChange={onValueChange} className={className}>
      <T.List className="flex gap-1 overflow-x-auto border-b border-slate-200">
        {tabs.map((t) => (
          <T.Trigger key={t.value} value={t.value}
            className="-mb-px flex shrink-0 items-center gap-1.5 border-b-2 border-transparent px-3.5 py-3 text-[0.8125rem] font-semibold text-slate-500 transition-colors hover:text-slate-900 data-[state=active]:border-primary data-[state=active]:text-primary">
            {t.label}
            {t.count !== undefined && <span className="rounded-full bg-slate-100 px-1.5 py-px text-[0.6875rem] font-semibold text-slate-600">{t.count}</span>}
          </T.Trigger>
        ))}
      </T.List>
      {children}
    </T.Root>
  );
}
export const TabPanel = ({ value, children, className }: { value: string; children: ReactNode; className?: string }) => (
  <T.Content value={value} className={cn("outline-none", className)}>{children}</T.Content>
);

export function Tooltip({ content, children }: { content: ReactNode; children: ReactNode }) {
  return (
    <TT.Root delayDuration={250}>
      <TT.Trigger asChild>{children}</TT.Trigger>
      <TT.Portal>
        <TT.Content sideOffset={5} className="z-50 max-w-xs rounded-lg bg-slate-900 px-2.5 py-1.5 text-xs text-white shadow-lift">{content}<TT.Arrow className="fill-slate-900" /></TT.Content>
      </TT.Portal>
    </TT.Root>
  );
}
export const TooltipProvider = TT.Provider;

export function Popover({ trigger, children, align = "end", open, onOpenChange, keepFocus }: { trigger: ReactNode; children: ReactNode; align?: "start" | "end" | "center"; open?: boolean; onOpenChange?: (o: boolean) => void; keepFocus?: boolean }) {
  return (
    <P.Root open={open} onOpenChange={onOpenChange}>
      <P.Trigger asChild>{trigger}</P.Trigger>
      <P.Portal>
        <P.Content align={align} sideOffset={8} onOpenAutoFocus={(e) => keepFocus && e.preventDefault()} className="z-50 rounded-xl border border-slate-200 bg-white shadow-lift outline-none">{children}</P.Content>
      </P.Portal>
    </P.Root>
  );
}
