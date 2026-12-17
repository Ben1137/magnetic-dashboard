import { Stack, Tabs, Text, Title } from "@mantine/core";
import { useSearchParams } from "react-router-dom";
import { useLang } from "../i18n";
import CheckFiles from "./field/CheckFiles";
import Observations from "./field/Observations";
import RemovedLog from "./field/RemovedLog";
import StoredFiles from "./field/StoredFiles";

export default function FieldFiles() {
  const { t } = useLang();
  const [sp, setSp] = useSearchParams();
  const tab = sp.get("tab") ?? "check";
  return (
    <Stack>
      <div>
        <Title order={3}>{t("קבצי שטח ותצפיות", "Field files and observations")}</Title>
        <Text c="dimmed" size="sm">
          {t("D מחושב בנוסחה של עמוס, C−(A−B), ונבדק גם בחישוב עצמאי. קריאה שחורגת ביותר מ-1.5' מחציון היום לא נכללת בממוצע היומי.",
            "D is computed with Amos' formula C−(A−B) and checked by an independent computation. A reading more than 1.5' from the day median is left out of the daily mean.")}
        </Text>
      </div>
      <Tabs value={tab} onChange={(v) => v && setSp({ tab: v }, { replace: true })} keepMounted={false}>
        <Tabs.List>
          <Tabs.Tab value="check">{t("בדיקה ושמירה", "Check and save")}</Tabs.Tab>
          <Tabs.Tab value="observations">{t("תצפיות", "Observations")}</Tabs.Tab>
          <Tabs.Tab value="stored">{t("קבצים שמורים והחלטות", "Stored files & decisions")}</Tabs.Tab>
          <Tabs.Tab value="log">{t("הוסרו ויומן", "Removed & log")}</Tabs.Tab>
        </Tabs.List>
        <Tabs.Panel value="check" pt="md"><CheckFiles /></Tabs.Panel>
        <Tabs.Panel value="observations" pt="md"><Observations /></Tabs.Panel>
        <Tabs.Panel value="stored" pt="md"><StoredFiles /></Tabs.Panel>
        <Tabs.Panel value="log" pt="md"><RemovedLog /></Tabs.Panel>
      </Tabs>
    </Stack>
  );
}
