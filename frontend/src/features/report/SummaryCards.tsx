import type { ReactNode } from "react";
import { Value } from "../../components/Value";
import type { Hardware } from "../../types";

const ram = (bytes: number) => `${Math.round((bytes / 1024 ** 3) * 10) / 10} GB`;
const disk = (bytes: number) => `${Math.round(bytes / 1e9)} GB`;

function Card({ title, headline, rows }: {
  title: string; headline: ReactNode; rows: [string, ReactNode][];
}) {
  return (
    <article className="card">
      <h3>{title}</h3>
      <p className="headline">{headline}</p>
      <dl>{rows.map(([label, value], i) => (
        <div key={i}><dt>{label}</dt><dd>{value}</dd></div>
      ))}</dl>
    </article>
  );
}

const none = <span className="missing">Not detected</span>;

export function SummaryCards({ hardware }: { hardware: Hardware }) {
  const { system, cpu, memory, storage, batteries, displays, network } = hardware;
  return (
    <div className="cards">
      <Card title="System" headline={<Value reading={system.model} />} rows={[
        ["Maker", <Value reading={system.manufacturer} />],
        ["Serial", <Value reading={system.serial} />],
        ["Part number", <Value reading={system.part_number} />],
        ["Board", <Value reading={system.board_model} />],
        ["Firmware", <Value reading={system.firmware} />],
      ]} />
      <Card title="Processor" headline={cpu ? <>
        <Value reading={cpu.vendor} /> <Value reading={cpu.model} /></> : none}
        rows={cpu ? [
          ["Cores", <Value reading={cpu.physical_cores} />],
          ["Threads", <Value reading={cpu.logical_cores} />],
          ["Base speed", <Value reading={cpu.base_speed_hz}
            format={(hz) => `${(hz / 1e9).toFixed(2)} GHz`} />],
        ] : []} />
      <Card title="Memory" headline={<Value reading={memory.total_bytes} format={ram} />}
        rows={memory.modules.flatMap((m, i): [string, ReactNode][] => [
          [`Module ${i + 1}`, <Value reading={m.size_bytes} format={ram} />],
          ["Type", <Value reading={m.memory_type} />],
          ["Speed", <Value reading={m.speed_mhz} format={(v) => `${v} MHz`} />],
          ["Maker", <Value reading={m.manufacturer} />],
        ])} />
      {storage.length === 0 && <Card title="Storage" headline={none} rows={[]} />}
      {storage.map((drive) => (
        <Card key={drive.device} title={drive.internal === false ? "Storage (external)" : "Storage"}
          headline={<Value reading={drive.size_bytes} format={disk} />} rows={[
            ["Model", <Value reading={drive.model} />],
            ["Serial", <Value reading={drive.serial} />],
            ["Type", <Value reading={drive.media_type} />],
            ["SMART", <Value reading={drive.smart_passed} format={(v) => (v ? "OK" : "Failed")} />],
            ["Power-on hours", <Value reading={drive.power_on_hours}
              format={(v) => v.toLocaleString("en-US")} />],
          ]} />
      ))}
      {batteries.length === 0 && <Card title="Battery" headline={none} rows={[]} />}
      {batteries.map((b, i) => (
        <Card key={i} title="Battery" headline={<>
          <Value reading={b.health_percent} format={(v) => `${v}% health`} /></>} rows={[
          ["Charge now", <Value reading={b.charge_percent} format={(v) => `${v}%`} />],
          ["Design capacity", <Value reading={b.design_capacity}
            format={(v) => `${v} ${b.capacity_unit}`} />],
          ["Current capacity", <Value reading={b.full_charge_capacity}
            format={(v) => `${v} ${b.capacity_unit}`} />],
          ["Cycles", <Value reading={b.cycle_count} />],
        ]} />
      ))}
      {displays.length === 0 && <Card title="Display" headline={none} rows={[]} />}
      {displays.map((d, i) => (
        <Card key={i} title={d.internal ? "Display" : "Display (external)"}
          headline={<Value reading={d.diagonal_inches} format={(v) => `${v.toFixed(1)}″`} />} rows={[
            ["Resolution", <Value reading={d.resolution} />],
            ["Panel ID", <Value reading={d.model} />],
          ]} />
      ))}
      <Card title="Network" headline={`${network.length} adapter${network.length === 1 ? "" : "s"}`}
        rows={network.map((a): [string, ReactNode] => [
          { WIFI: "Wi-Fi", BLUETOOTH: "Bluetooth", LAN: "LAN" }[a.kind] ?? a.kind,
          <Value reading={a.model} />,
        ])} />
    </div>
  );
}
