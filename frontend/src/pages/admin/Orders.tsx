import { OrdersList } from "../shared/Orders";
import { PageHeader } from "../../components/ui";

export default function AdminOrders() {
  return (
    <>
      <PageHeader title="Orders & disputes" subtitle="Administrators can view all orders and resolve disputed orders as completed or cancelled." />
      <OrdersList embedded />
    </>
  );
}
