"use client";
// The onboarding form at /onboarding (the folder name IS the URL: Next.js
// "file-based routing"). One page, every field from docs/api-contract.md
// "2. Onboarding". Food rules are required, everything else optional.
//
// Flow: sign-in check → load GET /vocab (chip labels) + GET /me (an existing
// profile pre-fills the form, so this page also works for editing) → user fills
// in the form → Finish → PUT /profile → back to the chat at "/".
// Walkthrough: docs/learning/onboarding-form.md

import { onAuthStateChanged } from "firebase/auth";
import { useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import Chip from "@/components/Chip";
import {
  getMe,
  getVocab,
  putProfile,
  type Budget,
  type CookingSkill,
  type ProfileUpdate,
  type SpiceLevel,
  type UserProfile,
  type Vocab,
  errorText,
} from "@/lib/api";
import { getFirebaseAuth } from "@/lib/firebase";

// Fixed choices that aren't in /vocab: they're Literal types in profile.py.
const SPICE: { id: SpiceLevel; label: string }[] = [
  { id: "none", label: "None" },
  { id: "mild", label: "Mild" },
  { id: "medium", label: "Medium" },
  { id: "hot", label: "Hot" },
];
const SKILL: { id: CookingSkill; label: string }[] = [
  { id: "beginner", label: "Beginner" },
  { id: "intermediate", label: "Intermediate" },
  { id: "advanced", label: "Advanced" },
];
const TIME: { id: 15 | 30 | 45 | 60; label: string }[] = [
  { id: 15, label: "15 min" },
  { id: 30, label: "30 min" },
  { id: 45, label: "45 min" },
  { id: 60, label: "60+ min" },
];
const BUDGET: { id: Budget; label: string }[] = [
  { id: "low", label: "Low" },
  { id: "medium", label: "Medium" },
  { id: "high", label: "High" },
];

const EMPTY_FORM: ProfileUpdate = {
  display_name: null,
  hard: { allergens: [], dietary_rules: [], other_allergens: [] },
  soft: { cuisines: {}, ingredients: {}, spice_tolerance: null },
  practical: { cooking_skill: null, equipment: [], typical_time_minutes: null, household_size: null, budget_level: null },
  about_me: null,
};

// Copy only the editable fields of a stored profile (drops timestamps etc.).
function toForm(p: UserProfile): ProfileUpdate {
  return { display_name: p.display_name, hard: p.hard, soft: p.soft, practical: p.practical, about_me: p.about_me };
}

// Add `id` to the list if missing, remove it if present.
function toggle(list: string[], id: string): string[] {
  return list.includes(id) ? list.filter((x) => x !== id) : [...list, id];
}

// A titled block of the form. `children` is whatever JSX is put between
// <Section> and </Section>, like a Streamlit `with st.container():` body.
function Section({ title, hint, children }: { title: string; hint?: string; children: ReactNode }) {
  return (
    <section className="space-y-2">
      <h2 className="font-semibold">{title}</h2>
      {hint && <p className="text-sm text-neutral-500">{hint}</p>}
      <div className="flex flex-wrap gap-2">{children}</div>
    </section>
  );
}

export default function Onboarding() {
  // useRouter: lets code change the URL (navigate) without a full page reload.
  const router = useRouter();
  const [vocab, setVocab] = useState<Vocab | null>(null);
  const [form, setForm] = useState<ProfileUpdate>(EMPTY_FORM);
  // Allergens and diets are required: the user must pick some OR press
  // "None" / "No rules". An empty list alone can't tell "none" from "skipped".
  const [allergensAnswered, setAllergensAnswered] = useState(false);
  const [dietsAnswered, setDietsAnswered] = useState(false);
  // Two fields kept as raw text while typing; converted on Finish.
  const [otherAllergens, setOtherAllergens] = useState("");
  const [household, setHousehold] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // On first render: wait for Firebase to say who is signed in, then load the
  // chip lists and any existing profile, both at once (Promise.all ≈ asyncio.gather).
  useEffect(() => {
    try {
      return onAuthStateChanged(getFirebaseAuth(), async (u) => {
        if (u === null) {
          router.replace("/"); // not signed in: the sign-in button lives on "/"
          return;
        }
        try {
          const [v, me] = await Promise.all([getVocab(), getMe()]);
          if (me.profile) {
            setForm(toForm(me.profile));
            setAllergensAnswered(true);
            setDietsAnswered(true);
            setOtherAllergens(me.profile.hard.other_allergens.join(", "));
            setHousehold(me.profile.practical.household_size?.toString() ?? "");
          } else {
            // Google gives us a name; pre-fill it, the user can change it.
            setForm({ ...EMPTY_FORM, display_name: u.displayName });
          }
          setVocab(v); // set last: the form appears once everything is in place
        } catch (e) {
          setError(errorText(e));
        }
      });
    } catch (e) {
      setError(errorText(e));
    }
  }, [router]);

  // Small helpers that change one part of `form`. `{...f, hard: {...}}` copies
  // the object with one key replaced: React only notices a change when it gets
  // a NEW object, so never mutate `form` in place.
  function setHard(patch: Partial<ProfileUpdate["hard"]>) {
    setForm((f) => ({ ...f, hard: { ...f.hard, ...patch } }));
  }
  function setSoft(patch: Partial<ProfileUpdate["soft"]>) {
    setForm((f) => ({ ...f, soft: { ...f.soft, ...patch } }));
  }
  function setPractical(patch: Partial<ProfileUpdate["practical"]>) {
    setForm((f) => ({ ...f, practical: { ...f.practical, ...patch } }));
  }

  // Cuisine chips cycle: neutral → like (+0.5) → dislike (−0.5) → neutral.
  function cycleCuisine(id: string) {
    const cuisines = { ...form.soft.cuisines };
    const weight = cuisines[id];
    if (weight === undefined) cuisines[id] = 0.5;
    else if (weight > 0) cuisines[id] = -0.5;
    else delete cuisines[id];
    setSoft({ cuisines });
  }

  async function handleFinish() {
    if (!allergensAnswered || !dietsAnswered) {
      setError('Please answer the food rules: pick your allergies and diets, or press "None" / "No rules".');
      return;
    }
    // Turn the raw text fields into what the API expects.
    const body: ProfileUpdate = {
      ...form,
      display_name: form.display_name?.trim() || null,
      hard: {
        ...form.hard,
        other_allergens: otherAllergens
          .split(",")
          .map((s) => s.trim())
          .filter((s) => s !== ""),
      },
      practical: { ...form.practical, household_size: household === "" ? null : Number(household) },
      about_me: form.about_me?.trim() || null,
    };
    setSaving(true);
    setError(null);
    try {
      await putProfile(body);
      router.replace("/"); // replace, not push: "Back" shouldn't return to the form
    } catch (e) {
      setError(errorText(e)); // e.g. a 422 ("validation_error") when the backend rejected a field
      setSaving(false);
    }
  }

  if (vocab === null) {
    return <main className="p-6">{error ? <pre className="whitespace-pre-wrap text-red-600">{error}</pre> : "Loading…"}</main>;
  }

  const { hard, soft, practical } = form;

  return (
    <main className="mx-auto max-w-2xl space-y-8 p-6">
      <header className="space-y-1">
        <h1 className="text-2xl font-bold">Tell us how you cook</h1>
        <p className="text-sm text-neutral-500">Only the food rules are required. You can change all of this later.</p>
      </header>

      <section className="space-y-2">
        <h2 className="font-semibold">Your name</h2>
        <input
          className="w-full rounded border p-2"
          maxLength={80}
          value={form.display_name ?? ""}
          onChange={(e) => setForm({ ...form, display_name: e.target.value })}
        />
      </section>

      <Section title="Allergies (required)" hint="Recipes will never contain these.">
        <Chip
          label="None"
          tone={allergensAnswered && hard.allergens.length === 0 ? "on" : "off"}
          onClick={() => {
            setHard({ allergens: [] });
            setAllergensAnswered(true);
          }}
        />
        {vocab.allergens.map((a) => (
          <Chip
            key={a.id}
            label={a.label}
            tone={hard.allergens.includes(a.id) ? "on" : "off"}
            onClick={() => {
              setHard({ allergens: toggle(hard.allergens, a.id) });
              setAllergensAnswered(true);
            }}
          />
        ))}
        <input
          className="w-full rounded border p-2 text-sm"
          placeholder="Something else? e.g. kiwi, coconut (comma-separated)"
          value={otherAllergens}
          onChange={(e) => setOtherAllergens(e.target.value)}
        />
      </Section>

      <Section title="Diet (required)">
        <Chip
          label="No rules"
          tone={dietsAnswered && hard.dietary_rules.length === 0 ? "on" : "off"}
          onClick={() => {
            setHard({ dietary_rules: [] });
            setDietsAnswered(true);
          }}
        />
        {vocab.diets.map((d) => (
          <Chip
            key={d.id}
            label={d.label}
            tone={hard.dietary_rules.includes(d.id) ? "on" : "off"}
            onClick={() => {
              setHard({ dietary_rules: toggle(hard.dietary_rules, d.id) });
              setDietsAnswered(true);
            }}
          />
        ))}
      </Section>

      <Section title="Cuisines" hint="Tap once to like (green), twice to dislike (red), three times to reset.">
        {vocab.cuisines.map((c) => {
          const w = soft.cuisines[c.id];
          return (
            <Chip
              key={c.id}
              label={c.label}
              tone={w === undefined ? "off" : w > 0 ? "like" : "dislike"}
              onClick={() => cycleCuisine(c.id)}
            />
          );
        })}
      </Section>

      {/* Single-choice rows: tapping the selected chip again clears it (all optional). */}
      <Section title="Spice">
        {SPICE.map((s) => (
          <Chip
            key={s.id}
            label={s.label}
            tone={soft.spice_tolerance === s.id ? "on" : "off"}
            onClick={() => setSoft({ spice_tolerance: soft.spice_tolerance === s.id ? null : s.id })}
          />
        ))}
      </Section>

      <Section title="Cooking skill">
        {SKILL.map((s) => (
          <Chip
            key={s.id}
            label={s.label}
            tone={practical.cooking_skill === s.id ? "on" : "off"}
            onClick={() => setPractical({ cooking_skill: practical.cooking_skill === s.id ? null : s.id })}
          />
        ))}
      </Section>

      <Section title="Time you usually have">
        {TIME.map((t) => (
          <Chip
            key={t.id}
            label={t.label}
            tone={practical.typical_time_minutes === t.id ? "on" : "off"}
            onClick={() =>
              setPractical({ typical_time_minutes: practical.typical_time_minutes === t.id ? null : t.id })
            }
          />
        ))}
      </Section>

      <Section title="Kitchen kit">
        {vocab.equipment.map((e) => (
          <Chip
            key={e.id}
            label={e.label}
            tone={practical.equipment.includes(e.id) ? "on" : "off"}
            onClick={() => setPractical({ equipment: toggle(practical.equipment, e.id) })}
          />
        ))}
      </Section>

      <Section title="Household">
        <label className="flex items-center gap-2 text-sm">
          People
          <input
            type="number"
            min={1}
            max={20}
            className="w-20 rounded border p-1"
            value={household}
            onChange={(e) => setHousehold(e.target.value)}
          />
        </label>
      </Section>

      <Section title="Budget">
        {BUDGET.map((b) => (
          <Chip
            key={b.id}
            label={b.label}
            tone={practical.budget_level === b.id ? "on" : "off"}
            onClick={() => setPractical({ budget_level: practical.budget_level === b.id ? null : b.id })}
          />
        ))}
      </Section>

      <section className="space-y-2">
        <h2 className="font-semibold">Anything else we should know?</h2>
        <p className="text-sm text-neutral-500">Tastes, habits, things you love or hate. Put allergies above, not here.</p>
        <textarea
          className="w-full rounded border p-2"
          rows={4}
          maxLength={1000}
          value={form.about_me ?? ""}
          onChange={(e) => setForm({ ...form, about_me: e.target.value })}
        />
      </section>

      {error && <pre className="whitespace-pre-wrap text-red-600">{error}</pre>}

      <button
        className="rounded bg-black px-4 py-2 text-white disabled:opacity-50"
        disabled={saving}
        onClick={handleFinish}
      >
        {saving ? "Saving…" : "Finish"}
      </button>
    </main>
  );
}
