import { CnbPage } from "./page";
import { ZaloPage } from "./zalo-accounts";
import { ZaloGroupsRoute } from "./zalo-groups";
import { sdk } from "./sdk";
import "./style.css";

sdk.register("cnb_assistant", {
  section: {title: "CNB Assistant", page: "cnb-assistant"},
  pages: [
    {id: "cnb-assistant", title: "CNB Assistant", component: CnbPage},
    {id: "zalo", title: "Tài khoản Zalo", component: ZaloPage},
    {id: "zalo-groups", title: "Nhóm Zalo & trả lời", component: ZaloGroupsRoute},
  ],
});
