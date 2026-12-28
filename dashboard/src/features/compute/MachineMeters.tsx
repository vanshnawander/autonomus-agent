import { LoadError, Meter, Spinner } from "@/components/ui";
import { useAsync } from "@/hooks/useAsync";
import { apiClient } from "@/lib/api";
import { fmtBytes } from "@/lib/format";
import type { SystemInfo } from "@/lib/types";

const share = (used: number, total: number) => (total ? (used / total) * 100 : 0);

function fanText(fan: NonNullable<SystemInfo["fan"]>): string {
  const speed = fan.rpm.length ? ` (${fan.rpm.map((rpm) => rpm.toLocaleString()).join(" and ")} rpm)` : "";
  if (fan.boosted) return `Fans at full speed${speed}${fan.automatic ? " while a run uses the GPU" : ", set by hand"}.`;
  return `Fans controlled by the laptop${speed}.`;
}

/** CPU, memory, disk and GPU use of the machine the orchestrator runs on. */
export function MachineMeters() {
  const { data, error, refresh } = useAsync(() => apiClient.systemInfo(), "system", 5000);
  if (error && !data) return <LoadError what="this machine" error={error} onRetry={refresh} />;
  if (!data) return <Spinner label="Reading usage…" />;
  return (
    <div className="meters">
      <Meter label="CPU load" percent={share(data.load_1m, data.cpu_count)} detail={`${data.load_1m.toFixed(1)} of ${data.cpu_count} cores`} />
      <Meter label="Memory" percent={share(data.memory.used, data.memory.total)} detail={`${fmtBytes(data.memory.used)} of ${fmtBytes(data.memory.total)}`} />
      <Meter label="Disk" percent={share(data.disk.used, data.disk.total)} detail={`${fmtBytes(data.disk.free)} free of ${fmtBytes(data.disk.total)}`} />
      {data.gpus.length === 0 && <p className="muted small">No GPU detected.</p>}
      {data.gpus.map((gpu) => (
        <div key={gpu.index} className="meters">
          <Meter label={`GPU ${gpu.index} compute`} percent={gpu.utilization} detail={`${Math.round(gpu.utilization)}%, ${gpu.name.replace("NVIDIA ", "")}`} />
          <Meter
            label={`GPU ${gpu.index} memory`}
            percent={share(gpu.memory_used, gpu.memory_total)}
            detail={`${fmtBytes(gpu.memory_used)} of ${fmtBytes(gpu.memory_total)}`}
          />
        </div>
      ))}
      {data.fan && (data.fan.available || data.fan.rpm.length > 0) && <p className="muted small">{fanText(data.fan)}</p>}
    </div>
  );
}
