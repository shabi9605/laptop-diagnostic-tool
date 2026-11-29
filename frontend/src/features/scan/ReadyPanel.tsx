import { useState } from "react";
import type { Health, Inventory } from "../../types";

const FIELDS: [keyof Inventory, string][] = [
  ["unit_id", "Unit ID"], ["lot_id", "Lot ID"], ["grade", "Grade"], ["user", "Operator"],
];

export function ReadyPanel({ health, onStart }: {
  health: Health; onStart: (inventory: Inventory) => void;
}) {
  const [inventory, setInventory] = useState<Inventory>(
    { unit_id: "", lot_id: "", grade: "", user: "" });

  if (!health.supported) {
    return (
      <section className="panel hero" role="alert">
        <h1>{health.os_name} is not supported yet</h1>
        <p className="lede">
          This build has no hardware collector for {health.os_name} ({health.architecture}), so no
          scan can be run.
        </p>
      </section>
    );
  }
  return (
    <form className="panel hero" onSubmit={(event) => { event.preventDefault(); onStart(inventory); }}>
      <p className="status-line"><span className="dot ok" />Ready</p>
      <h1>Diagnose this laptop</h1>
      <p className="lede">
        Reads the hardware of this {health.os_name} {health.os_version} machine and saves one JSON
        report. Takes about 10 seconds.
      </p>
      <fieldset>
        <legend>Inventory details <span className="muted">optional</span></legend>
        {FIELDS.map(([key, label]) => (
          <label key={key}>
            {label}
            <input
              value={inventory[key]} maxLength={64} autoComplete="off"
              onChange={(event) => setInventory({ ...inventory, [key]: event.target.value })}
            />
          </label>
        ))}
      </fieldset>
      <button className="primary" type="submit">Start diagnostic</button>
      <p className="notice">
        <strong>Read-only.</strong> Nothing on the drive, firmware or settings is changed; the only
        file written is the report. Personal files and Wi-Fi network names are not read, and no data
        leaves this computer.
      </p>
    </form>
  );
}
