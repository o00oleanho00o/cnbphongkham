import { CnbPage } from "./page";
import { ZaloPage } from "./zalo-accounts";
import { ZaloGroupsRoute } from "./zalo-groups";
import { ProfilePage } from "./profile-page";
import { PeoplePage } from "./people-page";
import { RemindersPage } from "./reminders-page";
import { PublicationsPage } from "./publications-page";
import { QuestionsPage } from "./questions-page";
import { DigestsPage } from "./digests-page";
import { sdk } from "./sdk";
import "./style.css";
const ResearchRoute=()=> <CnbPage initialTab="research"/>;

sdk.register("cnb_assistant", {
  section: {title: "CNB Assistant", page: "cnb-assistant"},
  pages: [
    {id: "cnb-assistant", title: "CNB Assistant", component: CnbPage},
    {id: "zalo", title: "Tài khoản Zalo", component: ZaloPage},
    {id: "zalo-groups", title: "Nhóm Zalo & trả lời", component: ZaloGroupsRoute},
    {id: "profile", title: "Thiết lập trợ lý", component: ProfilePage},
    {id: "people", title: "Con người", component: PeoplePage},
    {id: "reminders", title: "Lịch & nhắc hẹn", component: RemindersPage},
    {id: "publications", title: "Gửi lên nhóm", component: PublicationsPage},
    {id: "questions", title: "Hỏi & theo dõi", component: QuestionsPage},
    {id: "digests", title: "Lịch báo cáo", component: DigestsPage},
    {id: "research", title: "Nghiên cứu Web", component: ResearchRoute},
  ],
});
