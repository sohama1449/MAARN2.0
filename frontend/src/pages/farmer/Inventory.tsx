import { useQuery } from "@tanstack/react-query";
import { api } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import { INPUT_CATEGORIES, OPEN_CYCLE_STATUSES, useCycles, useFarms } from "../../lib/hooks";
import { date, label, money, num, todayISO } from "../../lib/format";
import { RecordManager } from "../../components/RecordManager";
import { PageHeader } from "../../components/ui";

export default function Inventory() {
  const { t } = useI18n();
  const farms = useFarms();
  const cycles = useCycles({ status: OPEN_CYCLE_STATUSES });
  const items = useQuery({ queryKey: ["inventory-items"], queryFn: async () => (await api.get("/inventory/items")).data as any[] });
  const itemOptions = (items.data || []).map((i) => ({ value: i.id, label: `${i.name} (${i.unit})` }));
  const cycleOptions = (cycles.data || []).map((c) => ({ value: c.id, label: `${c.crop_name} (${c.farm_name})` }));
  const itemName = (id: number) => items.data?.find((i) => i.id === id)?.name ?? `#${id}`;
  const inv = [["inventory-items"], ["inventory-purchases"], ["inventory-usage"], ["dashboard"]];

  return (
    <>
      <PageHeader title={t("inventory")} subtitle="Seeds, fertilizers, manure, pesticides, herbicides, irrigation materials and equipment. Balances update with every purchase and use." />
      <div className="space-y-6">
        <RecordManager<any>
          title="Inventory items" queryKey={["inventory-items"]} listUrl="/inventory/items" createUrl="/inventory/items" itemUrl={(i) => `/inventory/items/${i}`}
          emptyText="No inputs recorded yet." addLabel="Add item" invalidate={inv}
          fields={[
            { name: "name", label: "Product name", required: true },
            { name: "category", label: "Category", type: "select", required: true, options: INPUT_CATEGORIES },
            { name: "unit", label: "Unit", required: true, hint: "kg, litre, packet, bag…" },
            { name: "farm_id", label: "Farm (optional)", type: "select", options: (farms.data || []).map((f) => ({ value: f.id, label: f.name })) },
            { name: "nutrient_composition", label: "Nutrient composition", hint: "For fertilizers, e.g. N-P-K 19-19-19" },
            { name: "notes", label: "Notes", type: "textarea" },
          ]}
          columns={[
            { label: "Product", render: (r) => r.name },
            { label: "Category", render: (r) => label(r.category) },
            { label: "In stock", render: (r) => `${num(r.quantity_on_hand, 3)} ${r.unit}` },
            { label: "Composition", render: (r) => r.nutrient_composition ?? "—" },
          ]}
        />
        <RecordManager<any>
          title="Purchases" queryKey={["inventory-purchases"]} listUrl="/inventory/purchases" createUrl="/inventory/purchases" itemUrl={(i) => `/inventory/purchases/${i}`}
          emptyText="No purchases recorded." addLabel="Record purchase" allowEdit={false} invalidate={inv}
          fields={[
            { name: "input_item_id", label: "Item", type: "select", required: true, options: itemOptions },
            { name: "crop_cycle_id", label: "For crop cycle (optional)", type: "select", options: cycleOptions },
            { name: "purchased_on", label: "Purchase date", type: "date", required: true, defaultValue: todayISO() },
            { name: "quantity", label: "Quantity", type: "number", required: true, min: 0.001 },
            { name: "total_cost", label: "Total cost (Rs)", type: "number", required: true, min: 0 },
            { name: "supplier", label: "Supplier" },
            { name: "invoice_number", label: "Invoice number" },
            { name: "record_expense", label: "Record as expense", type: "checkbox", defaultValue: true },
            { name: "notes", label: "Notes", type: "textarea" },
          ]}
          columns={[
            { label: "Date", render: (r) => date(r.purchased_on) },
            { label: "Item", render: (r) => itemName(r.input_item_id) },
            { label: "Quantity", render: (r) => num(r.quantity, 3) },
            { label: "Cost", render: (r) => money(r.total_cost) },
            { label: "Supplier", render: (r) => r.supplier ?? "—" },
          ]}
        />
        <RecordManager<any>
          title="Usage (other than fertilizer applications)" queryKey={["inventory-usage"]} listUrl="/inventory/usage" createUrl="/inventory/usage" itemUrl={(i) => `/inventory/usage/${i}`}
          emptyText="No usage recorded." addLabel="Record usage" allowEdit={false} invalidate={inv}
          fields={[
            { name: "input_item_id", label: "Item", type: "select", required: true, options: itemOptions },
            { name: "crop_cycle_id", label: "Crop cycle (optional)", type: "select", options: cycleOptions },
            { name: "used_on", label: "Date", type: "date", required: true, defaultValue: todayISO() },
            { name: "quantity", label: "Quantity", type: "number", required: true, min: 0.001 },
            { name: "purpose", label: "Purpose / application details" },
          ]}
          columns={[
            { label: "Date", render: (r) => date(r.used_on) },
            { label: "Item", render: (r) => itemName(r.input_item_id) },
            { label: "Quantity", render: (r) => num(r.quantity, 3) },
            { label: "Purpose", render: (r) => r.purpose ?? "—" },
          ]}
        />
      </div>
    </>
  );
}
