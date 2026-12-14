import { Group, NumberInput, Select, SegmentedControl, Stack, Text, TextInput } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { calc, type Loc } from "../../api/client";
import { useLang } from "../../i18n";

export const BGY_LOC: Loc = { lat: 31 + 43 / 60 + 45 / 3600, lon: 35 + 4 / 60 + 20 / 3600, alt_km: 0.67, alt_ref: "msl" };

// "31.7291" | "31 43 45" | "31°43'45\"" | "31:43:45" -> decimal degrees (same rules as engine.parse_angle)
export function parseAngle(text: string): number | null {
  const nums = text.match(/\d+(?:\.\d+)?/g)?.map(Number);
  if (!nums?.length) return null;
  const v = nums[0] + (nums[1] ?? 0) / 60 + (nums[2] ?? 0) / 3600;
  return /^\s*-|[SW]\s*$/i.test(text) ? -v : v;
}

type Mode = "place" | "latlon" | "itm";
const GROUPS: Record<string, [string, string]> = { "תחנות": ["תחנות", "Stations"], "נקודות שדה": ["נקודות שדה", "Field points"] };

/** Location like NOAA: known place, lat/lon (decimal or DMS, N/S E/W) or Israeli grid (ITM). */
export default function LocationInput({ value, onChange, withAlt = false }: { value: Loc; onChange: (l: Loc) => void; withAlt?: boolean }) {
  const { t } = useLang();
  const places = useQuery({ queryKey: ["places"], queryFn: calc.places, staleTime: 600_000 });
  const [mode, setMode] = useState<Mode>("place");
  const [place, setPlace] = useState<string | null>("0");
  const [latT, setLatT] = useState(value.lat.toFixed(6));
  const [lonT, setLonT] = useState(value.lon.toFixed(6));
  const [ns, setNs] = useState("N");
  const [ew, setEw] = useState("E");
  const [itm, setItm] = useState<{ e: number; n: number }>({ e: 208600, n: 625800 });
  const [altM, setAltM] = useState<number>(Math.round(value.alt_km * 1000));

  const data = useMemo(() => {
    const groups = new Map<string, { value: string; label: string }[]>();
    (places.data ?? []).forEach((p, i) => {
      if (!groups.has(p.group)) groups.set(p.group, []);
      groups.get(p.group)!.push({ value: String(i), label: p.name });
    });
    return [...groups].map(([group, items]) => ({ group: GROUPS[group] ? t(...GROUPS[group]) : group, items }));
  }, [places.data, t]);

  // ITM -> lat/lon through the server (pyproj, EPSG:2039)
  const itmQ = useQuery({ queryKey: ["coords", itm], queryFn: () => calc.coords(itm), enabled: mode === "itm" });

  useEffect(() => {
    const alt_km = altM / 1000;
    if (mode === "place") {
      const p = places.data?.[Number(place)];
      if (p) {
        setAltM(Math.round(p.h_km * 1000));
        onChange({ ...value, lat: p.lat, lon: p.lon, alt_km: p.h_km });
      }
    } else if (mode === "latlon") {
      const la = parseAngle(latT), lo = parseAngle(lonT);
      if (la !== null && lo !== null) onChange({ ...value, lat: Math.abs(la) * (ns === "N" ? 1 : -1), lon: Math.abs(lo) * (ew === "E" ? 1 : -1), alt_km });
    } else if (itmQ.data) {
      onChange({ ...value, lat: itmQ.data.lat, lon: itmQ.data.lon, alt_km });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode, place, places.data, latT, lonT, ns, ew, itmQ.data]);

  const latErr = mode === "latlon" && parseAngle(latT) === null ? t("ערך לא תקין", "Invalid value") : undefined;
  const lonErr = mode === "latlon" && parseAngle(lonT) === null ? t("ערך לא תקין", "Invalid value") : undefined;

  return (
    <Stack gap="xs">
      <SegmentedControl size="xs" value={mode} onChange={(v) => setMode(v as Mode)}
        data={[{ value: "place", label: t("מקום מוכר", "Known place") }, { value: "latlon", label: t("קו רוחב/אורך", "Lat / Lon") }, { value: "itm", label: t("רשת ישראל (ITM)", "Israeli grid (ITM)") }]} />
      {mode === "place" && (
        <Select searchable data={data} value={place} onChange={setPlace} label={t("מקום", "Place")} nothingFoundMessage={t("לא נמצא", "Not found")} />
      )}
      {mode === "latlon" && (
        <Group grow align="flex-start">
          <Group gap={4} wrap="nowrap" align="flex-end">
            <TextInput className="ltr" label="Latitude" description={t("עשרוני או ° ' \"", "decimal or ° ' \"")} value={latT} error={latErr} onChange={(e) => setLatT(e.currentTarget.value)} />
            <SegmentedControl size="xs" value={ns} onChange={setNs} data={["N", "S"]} />
          </Group>
          <Group gap={4} wrap="nowrap" align="flex-end">
            <TextInput className="ltr" label="Longitude" description={t("עשרוני או ° ' \"", "decimal or ° ' \"")} value={lonT} error={lonErr} onChange={(e) => setLonT(e.currentTarget.value)} />
            <SegmentedControl size="xs" value={ew} onChange={setEw} data={["E", "W"]} />
          </Group>
        </Group>
      )}
      {mode === "itm" && (
        <Group grow>
          <NumberInput label="East (ITM)" value={itm.e} step={10} onChange={(v) => setItm({ ...itm, e: Number(v) })} />
          <NumberInput label="North (ITM)" value={itm.n} step={10} onChange={(v) => setItm({ ...itm, n: Number(v) })} />
        </Group>
      )}
      {withAlt && (
        <Group grow>
          <NumberInput label={t("גובה (מטר)", "Elevation (m)")} value={altM} step={10}
            onChange={(v) => { setAltM(Number(v) || 0); onChange({ ...value, alt_km: (Number(v) || 0) / 1000 }); }} />
          <Select label={t("ייחוס גובה", "Height reference")} value={value.alt_ref} allowDeselect={false}
            data={[{ value: "msl", label: t("פני הים (MSL)", "Mean sea level (MSL)") }, { value: "ellipsoid", label: t("אליפסואיד (GPS)", "Ellipsoid (GPS)") }]}
            onChange={(v) => onChange({ ...value, alt_ref: (v as Loc["alt_ref"]) ?? "msl" })} />
        </Group>
      )}
      <Text size="xs" c="dimmed" className="ltr">Lat {value.lat.toFixed(6)} · Lon {value.lon.toFixed(6)} · h {Math.round(value.alt_km * 1000)} m</Text>
    </Stack>
  );
}
