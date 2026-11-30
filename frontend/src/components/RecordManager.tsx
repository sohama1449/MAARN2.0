import { useMemo, useState, type ReactNode } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { api, errorMessage, fieldErrors } from "../lib/api";
import { clean } from "../lib/format";
import { Alert, Button, Card, EmptyState, Field, Input, Modal, QueryState, Select, Table, Td, Textarea } from "./ui";

export interface FieldDef {
  name: string;
  label: string;
  type?: "text" | "number" | "date" | "select" | "textarea" | "checkbox";
  required?: boolean;
  options?: { value: string | number; label: string }[];
  hint?: string;
  step?: string;
  min?: number;
  max?: number;
  defaultValue?: any;
}

export interface ColumnDef<T> {
  label: string;
  render: (row: T) => ReactNode;
}

const emptyToUndef = (v: unknown) => (v === "" || v === null || (typeof v === "number" && Number.isNaN(v)) ? undefined : v);

export function buildSchema(fields: FieldDef[]) {
  const shape: Record<string, z.ZodTypeAny> = {};
  for (const f of fields) {
    let s: z.ZodTypeAny;
    if (f.type === "number") {
      let n = z.number({ required_error: `${f.label} is required`, invalid_type_error: `${f.label} must be a number` });
      if (f.min !== undefined) n = n.min(f.min, `${f.label} must be at least ${f.min}`);
      if (f.max !== undefined) n = n.max(f.max, `${f.label} must be at most ${f.max}`);
      const toNum = (v: unknown) => {
        const e = emptyToUndef(v);
        return e === undefined ? undefined : Number(e);
      };
      s = z.preprocess(toNum, f.required ? n : n.optional());
    } else if (f.type === "checkbox") {
      s = z.boolean().optional();
    } else {
      const str = z.string().trim().max(5000);
      s = f.required ? str.min(1, `${f.label} is required`) : z.preprocess(emptyToUndef, str.optional());
    }
    shape[f.name] = s;
  }
  return z.object(shape);
}

export function DynamicForm({
  fields,
  defaults,
  onSubmit,
  submitLabel = "Save",
  onCancel,
}: {
  fields: FieldDef[];
  defaults?: Record<string, any>;
  onSubmit: (values: Record<string, any>) => Promise<void>;
  submitLabel?: string;
  onCancel?: () => void;
}) {
  const schema = useMemo(() => buildSchema(fields), [fields]);
  const initial = useMemo(() => {
    const d: Record<string, any> = {};
    for (const f of fields) d[f.name] = defaults?.[f.name] ?? f.defaultValue ?? (f.type === "checkbox" ? false : "");
    return d;
  }, [fields, defaults]);
  const { register, handleSubmit, formState, setError } = useForm<Record<string, any>>({ resolver: zodResolver(schema), defaultValues: initial });
  const [apiError, setApiError] = useState<string | null>(null);

  const submit = handleSubmit(async (values) => {
    setApiError(null);
    try {
      await onSubmit(values);
    } catch (e) {
      for (const fe of fieldErrors(e)) if (fields.some((f) => f.name === fe.field)) setError(fe.field, { message: fe.message });
      setApiError(errorMessage(e));
    }
  });

  return (
    <form onSubmit={submit} className="space-y-4" noValidate>
      {apiError && <Alert tone="error">{apiError}</Alert>}
      <div className="grid gap-4 sm:grid-cols-2">
        {fields.map((f) => {
          const err = formState.errors[f.name]?.message as string | undefined;
          const wide = f.type === "textarea";
          return (
            <div key={f.name} className={wide ? "sm:col-span-2" : ""}>
              {f.type === "checkbox" ? (
                <label className="flex items-center gap-2 pt-6 text-sm text-forest-900">
                  <input type="checkbox" className="h-4 w-4 rounded border-cream-200 text-forest-700" {...register(f.name)} />
                  {f.label}
                </label>
              ) : (
                <Field label={f.label} error={err} hint={f.hint} required={f.required}>
                  {f.type === "select" ? (
                    <Select options={f.options || []} placeholder="Select…" {...register(f.name)} />
                  ) : f.type === "textarea" ? (
                    <Textarea {...register(f.name)} />
                  ) : (
                    <Input type={f.type === "number" ? "number" : f.type === "date" ? "date" : "text"} step={f.step ?? (f.type === "number" ? "any" : undefined)} {...register(f.name)} />
                  )}
                </Field>
              )}
            </div>
          );
        })}
      </div>
      <div className="flex justify-end gap-2">
        {onCancel && (
          <Button type="button" variant="secondary" onClick={onCancel}>
            Cancel
          </Button>
        )}
        <Button type="submit" loading={formState.isSubmitting}>
          {submitLabel}
        </Button>
      </div>
    </form>
  );
}

/**
 * Generic list + create/edit/delete manager for farm records. Every action calls a real API endpoint.
 */
export function RecordManager<T extends { id: number }>({
  title,
  queryKey,
  listUrl,
  listParams,
  createUrl,
  itemUrl,
  fields,
  columns,
  fixed,
  emptyText,
  allowEdit = true,
  allowDelete = true,
  editMethod = "put",
  addLabel = "Add",
  readOnly,
  invalidate = [],
  toPayload,
  toDefaults,
}: {
  title: string;
  queryKey: unknown[];
  listUrl: string;
  listParams?: Record<string, any>;
  createUrl: string;
  itemUrl: (id: number) => string;
  fields: FieldDef[];
  columns: ColumnDef<T>[];
  fixed?: Record<string, any>;
  emptyText: string;
  allowEdit?: boolean;
  allowDelete?: boolean;
  editMethod?: "put" | "patch";
  addLabel?: string;
  readOnly?: boolean;
  invalidate?: unknown[][];
  toPayload?: (values: Record<string, any>) => Record<string, any>;
  toDefaults?: (row: T) => Record<string, any>;
}) {
  const qc = useQueryClient();
  const [editing, setEditing] = useState<T | null>(null);
  const [creating, setCreating] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const q = useQuery({ queryKey, queryFn: async () => (await api.get<T[]>(listUrl, { params: listParams })).data });

  const refresh = () => {
    qc.invalidateQueries({ queryKey });
    for (const k of invalidate) qc.invalidateQueries({ queryKey: k });
  };
  const del = useMutation({
    mutationFn: async (id: number) => api.delete(itemUrl(id)),
    onSuccess: refresh,
    onError: (e) => setActionError(errorMessage(e)),
  });

  const payload = (values: Record<string, any>) => {
    const v = { ...clean(values), ...(fixed || {}) };
    return toPayload ? toPayload(v) : v;
  };

  return (
    <Card
      title={title}
      actions={
        !readOnly && (
          <Button size="sm" onClick={() => setCreating(true)}>
            <Plus className="h-4 w-4" /> {addLabel}
          </Button>
        )
      }
    >
      {actionError && (
        <div className="mb-3">
          <Alert tone="error">{actionError}</Alert>
        </div>
      )}
      <QueryState isLoading={q.isLoading} error={q.error} onRetry={() => q.refetch()}>
        {!q.data?.length ? (
          <EmptyState title={emptyText} />
        ) : (
          <Table head={[...columns.map((c) => c.label), ...(readOnly ? [] : [""])]}>
            {q.data.map((row) => (
              <tr key={row.id}>
                {columns.map((c) => (
                  <Td key={c.label}>{c.render(row)}</Td>
                ))}
                {!readOnly && (
                  <Td className="text-right">
                    {allowEdit && (
                      <button className="mr-1 rounded p-1 text-forest-700 hover:bg-forest-50" onClick={() => setEditing(row)} aria-label="Edit">
                        <Pencil className="h-4 w-4" />
                      </button>
                    )}
                    {allowDelete && (
                      <button
                        className="rounded p-1 text-red-700 hover:bg-red-50"
                        aria-label="Delete"
                        onClick={() => {
                          setActionError(null);
                          if (window.confirm("Delete this record? This cannot be undone.")) del.mutate(row.id);
                        }}
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    )}
                  </Td>
                )}
              </tr>
            ))}
          </Table>
        )}
      </QueryState>
      <Modal open={creating} onClose={() => setCreating(false)} title={`${addLabel}`} wide>
        <DynamicForm
          fields={fields}
          onCancel={() => setCreating(false)}
          onSubmit={async (values) => {
            await api.post(createUrl, payload(values));
            setCreating(false);
            refresh();
          }}
        />
      </Modal>
      <Modal open={!!editing} onClose={() => setEditing(null)} title="Edit record" wide>
        {editing && (
          <DynamicForm
            fields={fields}
            defaults={toDefaults ? toDefaults(editing) : (editing as any)}
            onCancel={() => setEditing(null)}
            onSubmit={async (values) => {
              await api[editMethod](itemUrl(editing.id), payload(values));
              setEditing(null);
              refresh();
            }}
          />
        )}
      </Modal>
    </Card>
  );
}
