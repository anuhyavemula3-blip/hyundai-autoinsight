export type Vehicle = { img: string; fallback?: string; blurb: string; credit: string };

/* Licensed photography (see public/media/CREDITS.md). Keyed by the model label stored with each brochure. */
export const FLEET: Record<string, Vehicle> = {
  Alcazar: { img: "/media/alcazar.webp", fallback: "/media/alcazar.jpg", blurb: "Three-row SUV", credit: "Aman Automobiles, CC BY 3.0" },
  Creta: { img: "/media/creta.jpg", blurb: "Compact SUV", credit: "Chanokchon, CC BY-SA 4.0" },
  i20: { img: "/media/i20.jpg", blurb: "Premium hatchback", credit: "Alexander-93, CC BY-SA 4.0" },
  Aura: { img: "/media/aura.webp", fallback: "/media/aura.jpg", blurb: "Compact sedan", credit: "Aimho's Rebellion 8490s, CC BY-SA 4.0 (Grand i10 sedan, the Aura's sister model)" },
};

export const TOPICS = [
  { key: "features", label: "Key features", icon: "spark" },
  { key: "engine", label: "Engine & performance", icon: "bolt" },
  { key: "safety", label: "Safety", icon: "shield" },
  { key: "comfort", label: "Comfort", icon: "seat" },
  { key: "technology", label: "Technology", icon: "chip" },
  { key: "variants", label: "Variants", icon: "layers" },
] as const;

export type Topic = (typeof TOPICS)[number]["key"];

export function topicQuestion(topic: Topic, picked: string[], all: string[]): string {
  const names = picked.length ? picked : all;
  const list = names.length > 1 ? names.slice(0, -1).join(", ") + " and " + names[names.length - 1] : names[0];
  const subject = (n: string) => `Hyundai ${n}`;
  if (topic === "variants") return names.length === 1 ? `What are the differences between the ${names[0]} variants?` : `Compare the variants of the ${list}`;
  const what = { features: "key features", engine: "engine, power and transmission options", safety: "safety features", comfort: "comfort and convenience features", technology: "technology and connectivity features" }[topic];
  if (names.length === 1) return `What are the ${what} of the ${subject(names[0])}?`;
  return `Compare the ${list} on ${what}`;
}
