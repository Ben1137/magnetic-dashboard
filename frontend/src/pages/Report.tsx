import { Button, Group, Paper, SegmentedControl, Select, Stack, Text, Textarea, Title } from "@mantine/core";
import { IconDownload, IconExternalLink, IconPrinter } from "@tabler/icons-react";
import { useQuery } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { annualApi } from "../api/client";
import { useQC } from "../api/qc";
import { ErrorBox, Loading } from "../components/States";
import { useLang } from "../i18n";

export default function Report() {
  const { t, lang } = useLang();
  const { qc } = useQC();
  const prod = useQuery({ queryKey: ["annual", qc], queryFn: () => annualApi.product(qc) });
  const [year, setYear] = useState<string | null>(null);
  const [rlang, setRlang] = useState<string>(lang);
  const [notes, setNotes] = useState("");
  const [url, setUrl] = useState<string | null>(null);
  const frame = useRef<HTMLIFrameElement>(null);
  if (prod.isLoading) return <Loading />;
  if (prod.error) return <ErrorBox error={prod.error} />;
  const years = prod.data!.annual.map((a) => String(a.year)).reverse();
  const y = year ?? years[0];
  return (
    <Stack>
      <Title order={3}>{t("דוח שנתי", "Annual report")}</Title>
      <Paper withBorder radius="md" p="md">
        <Group align="flex-end" wrap="wrap">
          <Select w={110} label={t("שנה", "Year")} data={years} value={y} onChange={setYear} allowDeselect={false} />
          <div>
            <Text size="sm" fw={500} mb={4}>{t("שפת הדוח", "Report language")}</Text>
            <SegmentedControl value={rlang} onChange={setRlang} data={[{ value: "he", label: "עברית" }, { value: "en", label: "English" }]} />
          </div>
          <Textarea style={{ flex: 1, minWidth: 260 }} label={t("הערות לדוח", "Notes for the report")} autosize minRows={1} maxRows={5} value={notes} onChange={(e) => setNotes(e.currentTarget.value)} />
          <Button onClick={() => setUrl(annualApi.reportUrl(Number(y), qc, rlang, notes))}>{t("הפק דוח", "Generate report")}</Button>
        </Group>
        <Text size="xs" c="dimmed" mt="xs">{t("הדוח משתמש בסינון החריגים הנוכחי. ל-PDF: הדפסה ← שמירה כ-PDF.", "The report uses the current outlier filter. For a PDF: Print → Save as PDF.")}</Text>
      </Paper>
      {url && (
        <>
          <Group gap="xs">
            <Button size="xs" variant="light" leftSection={<IconPrinter size={16} />} onClick={() => frame.current?.contentWindow?.print()}>{t("הדפסה / PDF", "Print / PDF")}</Button>
            <Button size="xs" variant="light" component="a" href={url} target="_blank" leftSection={<IconExternalLink size={16} />}>{t("פתיחה בלשונית", "Open in a tab")}</Button>
            <Button size="xs" variant="light" component="a" href={url} download={`declination_report_${y}_${rlang}.html`} leftSection={<IconDownload size={16} />}>HTML</Button>
          </Group>
          <Paper withBorder radius="md" style={{ overflow: "hidden" }}>
            <iframe ref={frame} src={url} title="report" style={{ width: "100%", height: "75vh", border: 0, background: "white" }} />
          </Paper>
        </>
      )}
    </Stack>
  );
}
