import { ActionIcon, Alert, Badge, Button, Grid, Group, NumberInput, Paper, ScrollArea, SegmentedControl, Select, Stack, Table, Text, TextInput, Title, Tooltip } from "@mantine/core";
import { IconTrash } from "@tabler/icons-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { observations } from "../../api/client";
import { dateHe, dms } from "../../api/format";
import { useQC } from "../../api/qc";
import { today } from "../../components/calc/common";
import { ErrorBox, Loading } from "../../components/States";
import { useLang } from "../../i18n";

function AddForm() {
  const { t } = useLang();
  const qcl = useQueryClient();
  const [f, setF] = useState({ date: today(), time: "08:00", D: "", observer: "", file_id: "", reading: null as number | null, note: "" });
  const m = useMutation({ mutationFn: () => observations.add({ ...f, reading: f.reading }), onSuccess: () => { qcl.invalidateQueries(); setF({ ...f, D: "", file_id: "", reading: null, note: "" }); } });
  return (
    <Paper withBorder p="md" radius="md">
      <form onSubmit={(e) => { e.preventDefault(); m.mutate(); }}>
        <Stack gap="sm">
          <Title order={5}>{t("הזנת תצפית ידנית", "Manual observation entry")}</Title>
          <Group grow>
            <TextInput type="date" className="ltr" label={t("תאריך", "Date")} value={f.date} onChange={(e) => setF({ ...f, date: e.currentTarget.value })} required />
            <TextInput type="time" className="ltr" label={t("שעה", "Time")} value={f.time} onChange={(e) => setF({ ...f, time: e.currentTarget.value })} />
          </Group>
          <TextInput className="ltr" label="D" description={t("עשרוני (4.6745) או מעלות דקות שניות (4 40 28.2)", "decimal (4.6745) or deg min sec (4 40 28.2)")}
            value={f.D} onChange={(e) => setF({ ...f, D: e.currentTarget.value })} required />
          <Group grow>
            <TextInput className="ltr" label={t("מזהה קובץ", "File id")} placeholder="bgy101226in1" value={f.file_id} onChange={(e) => setF({ ...f, file_id: e.currentTarget.value })} />
            <NumberInput label={t("מערכה", "Set no.")} min={1} max={20} value={f.reading ?? ""} onChange={(v) => setF({ ...f, reading: v === "" ? null : Number(v) })} />
          </Group>
          <TextInput label={t("מודד", "Observer")} value={f.observer} onChange={(e) => setF({ ...f, observer: e.currentTarget.value })} />
          <TextInput label={t("הערה", "Note")} value={f.note} onChange={(e) => setF({ ...f, note: e.currentTarget.value })} />
          {m.error && <ErrorBox error={m.error} hint={false} />}
          {m.data && <Alert color="teal" py="xs">{t("נשמר", "Saved")}: <span className="ltr">{m.data.D_dms}</span></Alert>}
          <Button type="submit" loading={m.isPending}>{t("שמור", "Save")}</Button>
        </Stack>
      </form>
    </Paper>
  );
}

export function ReadingsTable({ fixedYear, height = 600 }: { fixedYear?: number; height?: number }) {
  const { t, lang } = useLang();
  const { qc } = useQC();
  const qcl = useQueryClient();
  const [yearSel, setYear] = useState(String(new Date().getFullYear()));
  const year = fixedYear ? String(fixedYear) : yearSel;
  const q = useQuery({ queryKey: ["readings", year, qc], queryFn: () => observations.list(Number(year), qc) });
  const setUse = useMutation({ mutationFn: (a: { id: number; use: boolean | null }) => observations.setUse(a.id, a.use), onSuccess: () => qcl.invalidateQueries() });
  const del = useMutation({ mutationFn: (id: number) => observations.remove(id), onSuccess: () => qcl.invalidateQueries() });
  const years = Array.from({ length: new Date().getFullYear() - 2019 }, (_, i) => String(new Date().getFullYear() - i));
  return (
    <Paper withBorder p="md" radius="md">
      <Group justify="space-between" mb="sm">
        <Title order={5}>{t("קריאות והחלטות שימוש", "Readings and use decisions")}</Title>
        {!fixedYear && <Select w={110} data={years} value={year} onChange={(v) => v && setYear(v)} allowDeselect={false} />}
      </Group>
      <Text size="xs" c="dimmed" mb="xs">
        {t("\"אוטומטי\" = לפי סינון החריגים. \"כלול\" / \"פסול\" = החלטה ידנית שגוברת על הסינון ונשמרת במסד.",
          "\"Auto\" = by the outlier filter. \"Use\" / \"Exclude\" = a manual decision that overrides the filter and is stored in the DB.")}
      </Text>
      {(setUse.error || del.error) && <ErrorBox error={setUse.error ?? del.error} hint={false} />}
      {q.isLoading ? <Loading /> : q.error ? <ErrorBox error={q.error} /> : (
        <ScrollArea h={height}>
          <Table striped stickyHeader verticalSpacing={4} miw={760}>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t("תאריך", "Date")}</Table.Th><Table.Th>{t("קובץ", "File")}</Table.Th><Table.Th>D</Table.Th>
                <Table.Th>{t("בממוצע", "In mean")}</Table.Th><Table.Th>{t("החלטה", "Decision")}</Table.Th><Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {[...(q.data ?? [])].reverse().map((r) => {
                const reason = lang === "he" ? r.flag_reason : r.flag_reason_en;
                return (
                  <Table.Tr key={r.obs_id}>
                    <Table.Td>{dateHe(r.datetime)} <Text span size="xs" c="dimmed" className="ltr">{r.datetime.slice(11, 16)}</Text></Table.Td>
                    <Table.Td className="ltr"><Text size="sm">{r.file_id ?? ""}</Text>{r.source_file === "manual entry" && <Badge size="xs" variant="outline">{t("ידני", "manual")}</Badge>}</Table.Td>
                    <Table.Td className="ltr">{dms(r.D_dd)}</Table.Td>
                    <Table.Td>
                      <Tooltip label={reason || t("תקין", "OK")} disabled={!reason}>
                        <Badge color={r.use ? "teal" : "red"} variant="light">{r.use ? t("כן", "Yes") : t("לא", "No")}</Badge>
                      </Tooltip>
                    </Table.Td>
                    <Table.Td>
                      <SegmentedControl size="xs" value={r.use_override === null ? "auto" : r.use_override ? "use" : "ex"}
                        onChange={(v) => setUse.mutate({ id: r.obs_id, use: v === "auto" ? null : v === "use" })}
                        data={[{ value: "auto", label: t("אוטומטי", "Auto") }, { value: "use", label: t("כלול", "Use") }, { value: "ex", label: t("פסול", "Exclude") }]} />
                    </Table.Td>
                    <Table.Td>
                      {r.source_file === "manual entry" && (
                        <ActionIcon variant="subtle" color="red" aria-label={t("מחיקה", "Delete")} onClick={() => del.mutate(r.obs_id)}><IconTrash size={16} /></ActionIcon>
                      )}
                    </Table.Td>
                  </Table.Tr>
                );
              })}
            </Table.Tbody>
          </Table>
        </ScrollArea>
      )}
    </Paper>
  );
}

export default function Observations() {
  return (
    <Grid>
      <Grid.Col span={{ base: 12, md: 4 }}><AddForm /></Grid.Col>
      <Grid.Col span={{ base: 12, md: 8 }}><ReadingsTable /></Grid.Col>
    </Grid>
  );
}
