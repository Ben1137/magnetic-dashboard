import { Button, Group } from "@mantine/core";
import { IconFileSpreadsheet, IconPhoto } from "@tabler/icons-react";
import Plotly from "plotly.js-dist-min";
import { useState, type RefObject } from "react";
import { downloadExcel, type SheetOut } from "../api/client";

/** Excel (server-formatted) and PNG (from the Plotly chart) downloads for any result. */
export default function ExportBar({ filename, sheets, plot }: { filename: string; sheets?: SheetOut[]; plot?: RefObject<HTMLElement | null> }) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  return (
    <Group gap="xs">
      {sheets && (
        <Button size="xs" variant="light" leftSection={<IconFileSpreadsheet size={16} />} loading={busy}
          onClick={async () => {
            setBusy(true); setErr(null);
            try { await downloadExcel(filename, sheets); } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
          }}>Excel</Button>
      )}
      {plot && (
        <Button size="xs" variant="light" leftSection={<IconPhoto size={16} />}
          onClick={() => plot.current && Plotly.downloadImage(plot.current as never, { format: "png", filename, width: 1400, height: 700, scale: 2 } as never)}>PNG</Button>
      )}
      {err && <span style={{ color: "var(--mantine-color-red-6)", fontSize: 12 }}>{err}</span>}
    </Group>
  );
}
