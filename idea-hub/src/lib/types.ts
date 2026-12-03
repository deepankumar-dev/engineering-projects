export type Template =
  | "dashboard"
  | "calculator"
  | "simulator"
  | "screener"
  | "journal"
  | "generator"
  | "comparator"
  | "tracker"
  | "feed";

export type Category =
  | "Trading & Markets"
  | "Investing Research"
  | "Business Platforms"
  | "News & Reading"
  | "Growth & Wellbeing";

export interface CalcField {
  key: string;
  label: string;
  type: "number" | "percent" | "currency" | "select" | "years";
  default: number | string;
  min?: number;
  max?: number;
  step?: number;
  options?: { label: string; value: string }[];
  suffix?: string;
}

export interface Idea {
  id: number;
  slug: string;
  title: string;
  category: Category;
  tagline: string;
  description: string;
  template: Template;
  resumePick?: boolean;
  tags: string[];
  seed: number;
  // template-specific config
  fields?: CalcField[];
  metrics?: string[];
  columns?: string[];
  entryFields?: { key: string; label: string; type: "text" | "textarea" | "number" | "select" | "date"; options?: string[] }[];
  sections?: string[];
  compareItems?: string[];
  compareMetrics?: string[];
  feedSources?: string[];
  promptHint?: string;
}
