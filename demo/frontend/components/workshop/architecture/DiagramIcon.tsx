import type { IconName } from "./scenarios";

export function DiagramIcon({ name }: { name: IconName }) {
  if (name === "pizza") {
    return (
      <span className="pizza-symbol" aria-hidden="true">
        <span />
        <span />
        <span />
        <span />
      </span>
    );
  }
  return (
    <span className="diagram-symbol" aria-hidden="true">
      {name}
    </span>
  );
}
