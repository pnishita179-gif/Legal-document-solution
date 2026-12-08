import { useState } from "react";
import { X } from "lucide-react";
import { Input } from "@/components/ui";
import { useBrands, useTaxonomy } from "@/hooks";

/** <option>s for every document type, grouped by family. */
export function TypeOptions({ autoLabel }: { autoLabel?: string }) {
  const { data: tax } = useTaxonomy();
  return (
    <>
      {autoLabel && <option value="Other">{autoLabel}</option>}
      {tax?.families.map((f) => <optgroup key={f.name} label={f.name}>{f.types.map((t) => <option key={t} value={t}>{t}</option>)}</optgroup>)}
      {!autoLabel && <option value="Other">Other</option>}
    </>
  );
}

export function FamilyOptions() {
  const { data: tax } = useTaxonomy();
  return <>{tax?.families.map((f) => <option key={f.name} value={f.name}>{f.name}</option>)}</>;
}

/** Pick one or more brands from the brand master list. Names not on the list can be typed too. */
export function BrandPicker({ value, onChange, id }: { value: string[]; onChange: (v: string[]) => void; id?: string }) {
  const { data: brands } = useBrands();
  const [text, setText] = useState("");
  const add = (raw: string) => {
    const name = raw.trim().replace(/,$/, "");
    if (!name) return;
    const known = brands?.find((b) => b.name.toLowerCase() === name.toLowerCase())?.name ?? name;
    if (!value.some((v) => v.toLowerCase() === known.toLowerCase())) onChange([...value, known]);
    setText("");
  };
  return (
    <div>
      <div className="flex flex-wrap gap-1.5">
        {value.map((b) => (
          <span key={b} className="inline-flex items-center gap-1 rounded-full border border-indigo-200 bg-indigo-50 px-2 py-0.5 text-xs text-indigo-700">
            {b}<button type="button" aria-label={`Remove ${b}`} onClick={() => onChange(value.filter((x) => x !== b))}><X className="h-3 w-3" /></button>
          </span>))}
      </div>
      <Input id={id} list="brand-master-list" className={value.length ? "mt-1.5" : ""} value={text} placeholder={value.length ? "Add another brand" : "Type a brand, e.g. Noklot"}
        onChange={(e) => { const v = e.target.value; if (v.endsWith(",")) add(v); else setText(v); }}
        onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); add(text); } }}
        onBlur={() => add(text)} />
      <datalist id="brand-master-list">{brands?.filter((b) => b.is_active).map((b) => <option key={b.id} value={b.name}>{b.therapy_area ?? ""}</option>)}</datalist>
    </div>
  );
}
