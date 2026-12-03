import { IconChartHistogram } from "@tabler/icons-react";

const TAILLES = {
  sm: { boite: "h-7 w-7", icone: 15 },
  md: { boite: "h-8 w-8", icone: 17 },
  lg: { boite: "h-12 w-12", icone: 24 },
};

export default function Logo({ size = "md" }) {
  const t = TAILLES[size] ?? TAILLES.md;
  return (
    <div className={`flex shrink-0 items-center justify-center rounded-lg bg-slate-900 text-white ${t.boite}`}>
      <IconChartHistogram size={t.icone} stroke={1.75} />
    </div>
  );
}
