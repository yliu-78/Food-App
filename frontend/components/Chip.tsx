// A pill-shaped toggle button: the building block of the onboarding form.
// `tone` picks the colour when selected: "on" (black) for a normal choice,
// "like" (green) / "dislike" (red) for the cuisine chips.
//
// It holds no state itself: the parent says whether it's selected and what to do
// on click ("controlled component"), like a Streamlit widget whose value you
// pass in and read back.

type Tone = "off" | "on" | "like" | "dislike";

const TONE_CLASSES: Record<Tone, string> = {
  off: "border-neutral-300 bg-white text-neutral-800",
  on: "border-black bg-black text-white",
  like: "border-green-700 bg-green-700 text-white",
  dislike: "border-red-700 bg-red-700 text-white",
};

export default function Chip({
  label,
  tone,
  onClick,
}: {
  label: string;
  tone: Tone;
  onClick: () => void;
}) {
  return (
    // type="button": inside a <form>, a plain <button> would submit the form.
    <button type="button" className={`rounded-full border px-3 py-1 text-sm ${TONE_CLASSES[tone]}`} onClick={onClick}>
      {label}
    </button>
  );
}
