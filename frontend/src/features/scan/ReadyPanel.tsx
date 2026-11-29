import type { Health } from "../../types";

export function ReadyPanel({ health, onStart }: {
  health: Health; onStart: () => void;
}) {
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
    <section className="panel hero">
      <p className="status-line"><span className="dot ok" />Ready</p>
      <h1>Diagnose this laptop</h1>
      <p className="lede">
        Reads the hardware of this {health.os_name} {health.os_version} machine and saves one JSON
        report. Takes about 10 seconds.
      </p>
      {!health.verified && (
        <p className="caution">
          The {health.os_name} ({health.architecture}) collector has not been checked on real
          hardware yet. Compare the results with the laptop before relying on them.
        </p>
      )}
      <button className="primary" type="button" onClick={onStart}>Start diagnostic</button>
      <p className="notice">
        <strong>Read-only.</strong> Nothing on the drive, firmware or settings is changed; the only
        file written is the report. Personal files and Wi-Fi network names are not read, and no data
        leaves this computer.
      </p>
      <p className="notice">Reports are saved in <span className="mono path">{health.report_directory}</span></p>
    </section>
  );
}
