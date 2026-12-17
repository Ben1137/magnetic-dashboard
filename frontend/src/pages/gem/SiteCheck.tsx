import { ActionIcon, Alert, Badge, Button, Checkbox, Group, NumberInput, Paper, SimpleGrid, Stack, Stepper, Table, Text, TextInput, Title } from "@mantine/core";
import { useDebouncedValue } from "@mantine/hooks";
import { IconClock, IconTrash } from "@tabler/icons-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { siteCheckApi, type SiteCheckBody, type SiteEval, type SitePos, type SiteReadings } from "../../api/client";
import ExportBar from "../../components/ExportBar";
import StatCard from "../../components/StatCard";
import { ErrorBox } from "../../components/States";
import { useLang } from "../../i18n";

const COLOR = { pass: "#2b8a3e", marginal: "#e67700", fail: "#c92a2a" } as const;
const nowLocal = () => {
  const d = new Date();
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
};

/** Cross of the five points: the current one highlighted, results coloured by status. */
function Cross({ active, res, distance }: { active?: SitePos; res?: SiteEval; distance: number }) {
  const S = 260, c = S / 2, arm = 90;
  const pos: Record<string, [number, number]> = { C: [c, c], N: [c, c - arm], E: [c + arm, c], S: [c, c + arm], W: [c - arm, c] };
  const row = (p: string) => res?.rows?.find((r) => r.pos === p);
  return (
    <svg width={S} height={S} viewBox={`0 0 ${S} ${S}`} style={{ maxWidth: "100%" }}>
      <line x1={c} y1={c - arm} x2={c} y2={c + arm} stroke="#adb5bd" strokeWidth={2} />
      <line x1={c - arm} y1={c} x2={c + arm} y2={c} stroke="#adb5bd" strokeWidth={2} />
      <text x={c + 6} y={c - arm / 2} fontSize={11} fill="#868e96" direction="ltr">{distance} m</text>
      {Object.entries(pos).map(([p, [x, y]]) => {
        const r = row(p);
        const isActive = active === p || (active === "C2" && p === "C");
        const fill = r ? COLOR[r.status] : p === "C" && res?.points?.C ? "#1c7ed6" : res?.points?.[p] ? "#495057" : "#fff";
        return (
          <g key={p}>
            <circle cx={x} cy={y} r={isActive ? 22 : 17} fill={fill} stroke={isActive ? "#1c7ed6" : "#495057"} strokeWidth={isActive ? 4 : 1.5} />
            <text x={x} y={y + 5} fontSize={14} fontWeight={700} textAnchor="middle" fill={fill === "#fff" ? "#212529" : "#fff"}>{p}</text>
            {r && <text x={x} y={p === "S" ? y + 40 : y - 28} fontSize={12} fontWeight={700} textAnchor="middle" fill={COLOR[r.status]} direction="ltr">{r.dF_nT >= 0 ? "+" : ""}{r.dF_nT.toFixed(1)} nT</text>}
          </g>
        );
      })}
    </svg>
  );
}

function ReadingStep({ value, onChange, hint }: { value: SiteReadings[SitePos]; onChange: (v: SiteReadings[SitePos]) => void; hint: string }) {
  const { t } = useLang();
  const vals = value?.values ?? [null, null, null];
  const setVal = (i: number, v: number | null) => {
    const nv = [...vals];
    nv[i] = v;
    onChange({ values: nv, t: value?.t || (v != null ? nowLocal() : null) });
  };
  return (
    <Stack gap="sm">
      <Text fz="lg" fw={600}>{hint}</Text>
      <SimpleGrid cols={{ base: 1, xs: 3 }}>
        {[0, 1, 2].map((i) => (
          <NumberInput key={i} size="xl" inputMode="decimal" decimalScale={2} hideControls placeholder={i === 0 ? "F (nT)" : t("קריאה נוספת (רשות)", "Extra reading (optional)")}
            label={i === 0 ? t("קריאה 1", "Reading 1") : t(`קריאה ${i + 1}`, `Reading ${i + 1}`)} value={vals[i] ?? ""} onChange={(v) => setVal(i, v === "" ? null : Number(v))} />
        ))}
      </SimpleGrid>
      <Group align="flex-end">
        <TextInput className="ltr" type="datetime-local" step={1} label={t("שעת הקריאה", "Reading time")} value={value?.t ?? ""} onChange={(e) => onChange({ values: vals, t: e.currentTarget.value || null })} w={260} />
        <Button variant="light" leftSection={<IconClock size={16} />} onClick={() => onChange({ values: vals, t: nowLocal() })}>{t("עכשיו", "Now")}</Button>
      </Group>
    </Stack>
  );
}

function SavedChecks() {
  const { t } = useLang();
  const qcl = useQueryClient();
  const q = useQuery({ queryKey: ["sitechecks"], queryFn: siteCheckApi.list });
  const del = useMutation({ mutationFn: siteCheckApi.remove, onSuccess: () => qcl.invalidateQueries({ queryKey: ["sitechecks"] }) });
  if (q.error) return <ErrorBox error={q.error} hint={false} />;
  const rows = q.data ?? [];
  return (
    <Paper withBorder radius="md" p="md">
      <Group justify="space-between" mb="xs">
        <Title order={6}>{t("בדיקות אתר שמורות", "Saved site checks")}</Title>
        {rows.length > 0 && <ExportBar filename="site_checks" sheets={[{ name: "Site checks", rows }]} />}
      </Group>
      {rows.length === 0 ? <Text size="sm" c="dimmed">{t("עדיין אין בדיקות שמורות.", "No saved checks yet.")}</Text> : (
        <Table.ScrollContainer minWidth={640}>
          <Table striped verticalSpacing={4} fz="sm">
            <Table.Thead><Table.Tr><Table.Th>{t("תאריך", "Date")}</Table.Th><Table.Th>{t("אתר", "Site")}</Table.Th><Table.Th>{t("תוצאה", "Result")}</Table.Th>
              <Table.Th>{t("ΔF מרבי", "Max ΔF")}</Table.Th><Table.Th>{t("גרדיאנט", "Gradient")}</Table.Th><Table.Th>{t("סחיפה", "Drift")}</Table.Th><Table.Th>{t("מודד", "Operator")}</Table.Th><Table.Th /></Table.Tr></Table.Thead>
            <Table.Tbody>
              {rows.map((r) => (
                <Table.Tr key={r.check_id}>
                  <Table.Td className="ltr">{(r.check_time ?? r.created_at)?.slice(0, 16).replace("T", " ")}</Table.Td><Table.Td>{r.site ?? "—"}</Table.Td>
                  <Table.Td><Badge color={r.status === "pass" ? "green" : r.status === "marginal" ? "orange" : "red"}>{r.status}</Badge></Table.Td>
                  <Table.Td className="ltr">{r.max_df_nt.toFixed(1)} nT</Table.Td><Table.Td className="ltr">{r.gradient_nt_m.toFixed(2)} nT/m</Table.Td>
                  <Table.Td className="ltr">{r.drift_nt == null ? "—" : `${r.drift_nt.toFixed(1)} nT`}</Table.Td><Table.Td>{r.operator ?? ""}</Table.Td>
                  <Table.Td><ActionIcon variant="subtle" color="red" onClick={() => window.confirm(t("למחוק את הבדיקה?", "Delete this check?")) && del.mutate(r.check_id)}><IconTrash size={16} /></ActionIcon></Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
    </Paper>
  );
}

export default function SiteCheck() {
  const { t } = useLang();
  const qcl = useQueryClient();
  const [step, setStep] = useState(0);
  const [setup, setSetup] = useState({ site: "", itm_e: null as number | null, itm_n: null as number | null, distance_m: 5, tol_nT: 10, operator: "", instrument: "GSM-19", closing: true, note: "" });
  const [readings, setReadings] = useState<SiteReadings>({});
  const positions: SitePos[] = setup.closing ? ["C", "N", "E", "S", "W", "C2"] : ["C", "N", "E", "S", "W"];
  const body: SiteCheckBody = {
    readings, distance_m: setup.distance_m, tol_nT: setup.tol_nT, date: (readings.C?.t ?? nowLocal()).slice(0, 10), site: setup.site || undefined,
    itm_e: setup.itm_e, itm_n: setup.itm_n, operator: setup.operator || undefined, instrument: setup.instrument || undefined, note: setup.note || undefined,
  };
  const [dBody] = useDebouncedValue(body, 300);
  const ev = useQuery({ queryKey: ["sitecheck-eval", dBody], queryFn: () => siteCheckApi.evaluate(dBody), enabled: Object.keys(readings).length > 0 });
  const save = useMutation({ mutationFn: () => siteCheckApi.save(body), onSuccess: () => qcl.invalidateQueries({ queryKey: ["sitechecks"] }) });
  const r = ev.data;
  const d = setup.distance_m;
  const hint: Record<SitePos, string> = {
    C: t("עמדו עם החיישן מעל מרכז האתר (מקום עמוד המדידה) וקראו את F.", "Hold the sensor over the centre of the site (the pillar) and read F."),
    N: t(`צעדו ${d} מ' צפונה מהמרכז (לפי מצפן) וקראו.`, `Walk ${d} m north of the centre (by compass) and read.`),
    E: t(`צעדו ${d} מ' מזרחה מהמרכז וקראו.`, `Walk ${d} m east of the centre and read.`),
    S: t(`צעדו ${d} מ' דרומה מהמרכז וקראו.`, `Walk ${d} m south of the centre and read.`),
    W: t(`צעדו ${d} מ' מערבה מהמרכז וקראו.`, `Walk ${d} m west of the centre and read.`),
    C2: t("חזרו למרכז וקראו שוב. כך מתקנים את השינוי בשדה בזמן הבדיקה.", "Return to the centre and read again; this removes the change of the field during the check."),
  };
  const label: Record<SitePos, string> = { C: t("מרכז", "Centre"), N: t("צפון", "North"), E: t("מזרח", "East"), S: t("דרום", "South"), W: t("מערב", "West"), C2: t("מרכז שוב", "Centre again") };
  const last = positions.length + 1;
  const reset = () => { setReadings({}); setStep(0); save.reset(); };
  const statusText = (s?: string) => s === "pass" ? t("האתר נקי", "Site is clean") : s === "marginal" ? t("גבולי", "Marginal") : t("האתר מופרע", "Site is disturbed");
  return (
    <Stack>
      <Text size="sm" c="dimmed">
        {t(`בדיקת ניקיון מגנטי של אתר לפני מדידה או הצבת עמוד: קריאת F במרכז ובארבע נקודות במרחק ${d} מ'. האתר נקי אם אף נקודה לא שונה מהמרכז ביותר מהסף (10 nT ≈ ‎1′ בדקלינציה). המסך מותאם לטאבלט ולטלפון.`,
          `Magnetic cleanliness check of a site before a measurement or a new pillar: read F at the centre and at four points ${d} m away. The site is clean when no point differs from the centre by more than the tolerance (10 nT ≈ 1′ of declination). Works on a tablet or phone.`)}
      </Text>
      <Paper withBorder radius="md" p="md">
        <Stepper active={step} onStepClick={setStep} size="sm" allowNextStepsSelect={false} wrap>
          <Stepper.Step label={t("פרטים", "Setup")}>
            <SimpleGrid cols={{ base: 1, sm: 2, md: 4 }} mt="md">
              <TextInput size="md" label={t("אתר / נקודה", "Site / point")} value={setup.site} onChange={(e) => setSetup({ ...setup, site: e.currentTarget.value })} />
              <NumberInput size="md" label="ITM E" value={setup.itm_e ?? ""} onChange={(v) => setSetup({ ...setup, itm_e: v === "" ? null : Number(v) })} hideControls />
              <NumberInput size="md" label="ITM N" value={setup.itm_n ?? ""} onChange={(v) => setSetup({ ...setup, itm_n: v === "" ? null : Number(v) })} hideControls />
              <TextInput size="md" label={t("מודד", "Operator")} value={setup.operator} onChange={(e) => setSetup({ ...setup, operator: e.currentTarget.value })} />
              <NumberInput size="md" label={t("מרחק מהמרכז (מ')", "Distance from centre (m)")} min={0.5} max={200} value={setup.distance_m} onChange={(v) => setSetup({ ...setup, distance_m: Number(v) || 5 })} />
              <NumberInput size="md" label={t("סף (nT)", "Tolerance (nT)")} min={1} max={1000} value={setup.tol_nT} onChange={(v) => setSetup({ ...setup, tol_nT: Number(v) || 10 })} />
              <TextInput size="md" label={t("מכשיר", "Instrument")} value={setup.instrument} onChange={(e) => setSetup({ ...setup, instrument: e.currentTarget.value })} />
              <Checkbox mt="xl" label={t("קריאת מרכז חוזרת בסוף (מומלץ)", "Repeat the centre reading at the end (recommended)")} checked={setup.closing} onChange={(e) => setSetup({ ...setup, closing: e.currentTarget.checked })} />
            </SimpleGrid>
          </Stepper.Step>
          {positions.map((p) => (
            <Stepper.Step key={p} label={label[p]}>
              <Group align="flex-start" mt="md" wrap="wrap" gap="xl">
                <Cross active={p} res={r} distance={d} />
                <div style={{ flex: 1, minWidth: 280 }}><ReadingStep hint={hint[p]} value={readings[p]} onChange={(v) => setReadings({ ...readings, [p]: v })} /></div>
              </Group>
            </Stepper.Step>
          ))}
          <Stepper.Completed>
            {!r?.complete ? (
              <Alert color="yellow" mt="md">{t("חסרות קריאות: ", "Missing readings: ")}{(r?.missing ?? ["C", "N", "E", "S", "W"]).map((m) => label[m as SitePos]).join(", ")}</Alert>
            ) : (
              <Stack mt="md">
                <Alert color={r.status === "pass" ? "green" : r.status === "marginal" ? "orange" : "red"} title={statusText(r.status)}>
                  {t(`ΔF מרבי ${r.max_dF_nT!.toFixed(1)} nT בנקודה ${label[r.worst!]} (סף ${r.tol_nT} nT), כלומר עד כ-${r.dD_arcmin_max!.toFixed(1)}′ בדקלינציה.`,
                    `Max ΔF ${r.max_dF_nT!.toFixed(1)} nT at ${label[r.worst!]} (tolerance ${r.tol_nT} nT), i.e. up to about ${r.dD_arcmin_max!.toFixed(1)}′ of declination.`)}
                  {r.drift_ok === false && <div>{t(`השדה השתנה ב-${r.drift_total_nT!.toFixed(1)} nT בזמן הבדיקה (תוקן לינארית). כדאי לבדוק את Kp ולחזור על הבדיקה ביום שקט.`, `The field changed by ${r.drift_total_nT!.toFixed(1)} nT during the check (corrected linearly). Check Kp and repeat on a quiet day.`)}</div>}
                  {r.unstable && r.unstable.length > 0 && <div>{t(`קריאות לא יציבות (פיזור מעל חצי הסף): ${r.unstable.join(", ")}`, `Unstable readings (spread over half the tolerance): ${r.unstable.join(", ")}`)}</div>}
                </Alert>
                <Group align="flex-start" wrap="wrap" gap="xl">
                  <Cross res={r} distance={d} />
                  <Stack style={{ flex: 1, minWidth: 280 }}>
                    <SimpleGrid cols={{ base: 2 }}>
                      <StatCard label={t("ΔF מרבי", "Max ΔF")} value={`${r.max_dF_nT!.toFixed(1)} nT`} sub={label[r.worst!]} />
                      <StatCard label={t("גרדיאנט אופקי", "Horizontal gradient")} value={`${r.gradient_nT_m!.total.toFixed(2)} nT/m`} sub={t(`כיוון ${r.gradient_nT_m!.azimuth_deg.toFixed(0)}°`, `towards ${r.gradient_nT_m!.azimuth_deg.toFixed(0)}°`)} />
                      <StatCard label={t("טווח F", "F range")} value={`${r.range_nT!.toFixed(1)} nT`} sub={t("אחרי תיקון סחיפה", "after drift correction")} />
                      <StatCard label={t("סחיפה בזמן הבדיקה", "Drift during the check")} value={r.drift_total_nT == null ? "—" : `${r.drift_total_nT.toFixed(1)} nT`} sub={r.drift_total_nT == null ? t("ללא קריאה חוזרת", "no closing reading") : ""} />
                    </SimpleGrid>
                    <Table verticalSpacing={4} fz="sm">
                      <Table.Thead><Table.Tr><Table.Th>{t("נקודה", "Point")}</Table.Th><Table.Th>F</Table.Th><Table.Th>{t("תיקון סחיפה", "Drift corr.")}</Table.Th><Table.Th>ΔF</Table.Th><Table.Th>n</Table.Th></Table.Tr></Table.Thead>
                      <Table.Tbody>{r.rows!.map((x) => (
                        <Table.Tr key={x.pos}><Table.Td>{label[x.pos]}</Table.Td><Table.Td className="ltr">{x.F.toFixed(1)}</Table.Td><Table.Td className="ltr">{x.drift_corr_nT.toFixed(1)}</Table.Td>
                          <Table.Td className="ltr" style={{ color: COLOR[x.status], fontWeight: 700 }}>{x.dF_nT >= 0 ? "+" : ""}{x.dF_nT.toFixed(1)}</Table.Td><Table.Td>{x.n}</Table.Td></Table.Tr>
                      ))}</Table.Tbody>
                    </Table>
                  </Stack>
                </Group>
                <TextInput label={t("הערה", "Note")} value={setup.note} onChange={(e) => setSetup({ ...setup, note: e.currentTarget.value })} />
                <Group>
                  <Button size="md" onClick={() => save.mutate()} loading={save.isPending} disabled={!!save.data}>{save.data ? t(`נשמר (#${save.data.check_id})`, `Saved (#${save.data.check_id})`) : t("שמור במסד", "Save to the database")}</Button>
                  <Button size="md" variant="light" onClick={reset}>{t("בדיקה חדשה", "New check")}</Button>
                  <ExportBar filename={`site_check_${setup.site || "site"}`} sheets={[{ name: "Site check", rows: r.rows!.map((x) => ({ site: setup.site, ...x })) }]} />
                </Group>
                {save.error && <ErrorBox error={save.error} hint={false} />}
              </Stack>
            )}
          </Stepper.Completed>
        </Stepper>
        <Group justify="space-between" mt="lg">
          <Button size="md" variant="default" onClick={() => setStep((s) => Math.max(0, s - 1))} disabled={step === 0}>{t("הקודם", "Back")}</Button>
          {step < last && (
            <Button size="md" onClick={() => setStep((s) => Math.min(last, s + 1))}
              disabled={step > 0 && step <= positions.length && !(readings[positions[step - 1]]?.values ?? []).some((v) => v != null)}>
              {step === positions.length ? t("לתוצאה", "Result") : t("הבא", "Next")}
            </Button>
          )}
        </Group>
      </Paper>
      <SavedChecks />
    </Stack>
  );
}
