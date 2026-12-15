import {
  ArrowDown,
  ArrowDownUp,
  ArrowUp,
  ChevronLeft,
  ChevronRight,
  ListFilter,
  ReceiptText,
  Search,
  X,
} from "lucide-react";
import { Dialog } from "radix-ui";
import {
  createColumnHelper,
  createPaginatedRowModel,
  createSortedRowModel,
  rowPaginationFeature,
  rowSortingFeature,
  sortFn_alphanumeric,
  sortFn_text,
  tableFeatures,
  useTable,
} from "@tanstack/react-table";
import { useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import Decimal from "decimal.js";
import { count, dateKey, money, shortId, timeLabel, type Usage } from "./data";
import { Button } from "./components/ui/button";
import {
  CopyButton,
  Empty,
  ErrorBox,
  Load,
  PageTitle,
  Sample,
  Status,
} from "./ui";
import { ledgerReport } from "./api";
import { useReport } from "./report";

const features = tableFeatures({
  rowSortingFeature,
  sortedRowModel: createSortedRowModel(),
  sortFns: { alphanumeric: sortFn_alphanumeric, text: sortFn_text },
  rowPaginationFeature,
  paginatedRowModel: createPaginatedRowModel(),
});
const helper = createColumnHelper<typeof features, Usage>();
const columns = helper.columns([
  helper.accessor("request_id", { header: "Request ID", sortFn: "text" }),
  helper.accessor("operation", {
    header: "Operation",
    sortFn: "text",
    cell: (info) => (
      <span className="operation-tag capitalize">{info.getValue()}</span>
    ),
  }),
  helper.accessor("status", {
    header: "Status",
    sortFn: "text",
    cell: (info) => <Status value={info.getValue()} />,
  }),
  helper.accessor(
    (row) => row.input_tokens + row.output_tokens + row.thinking_tokens,
    {
      id: "tokens",
      header: "Tokens",
      cell: (info) => <span className="mono">{count(info.getValue())}</span>,
    },
  ),
  helper.accessor("reserved_cost", {
    header: "Reserved",
    sortFn: (a, b) =>
      new Decimal(a.original.reserved_cost).comparedTo(
        b.original.reserved_cost,
      ),
    cell: (info) => (
      <span className="mono muted">{money(info.getValue(), 6)}</span>
    ),
  }),
  helper.accessor("actual_cost", {
    header: "Actual",
    sortFn: (a, b) =>
      new Decimal(a.original.actual_cost).comparedTo(b.original.actual_cost),
    cell: (info) => <span className="mono">{money(info.getValue(), 6)}</span>,
  }),
  helper.accessor("created_at", {
    header: "Created",
    sortFn: "text",
    cell: (info) => (
      <span className="mono muted">{timeLabel(info.getValue())}</span>
    ),
  }),
]);

export function Ledger() {
  const { result, retry } = useReport(ledgerReport);
  return (
    <>
      <PageTitle
        title="Usage ledger"
        description="Search, filter, and inspect metered gateway operations."
        actions={<Sample />}
      />
      {result.state === "loading" && (
        <div className="panel">
          <Load label="Loading usage records" />
        </div>
      )}
      {result.state === "error" && (
        <>
          <ErrorBox error={{ text: result.text, offline: false }} />
          <Button onClick={retry}>Retry</Button>
        </>
      )}
      {result.state === "ready" && (
        <LedgerTable records={result.value.records} />
      )}
    </>
  );
}

function LedgerTable({ records }: { records: Usage[] }) {
  const [search, setSearch] = useState("");
  const [operation, setOperation] = useState("");
  const [status, setStatus] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [params, setParams] = useSearchParams();
  const opener = useRef<HTMLElement | null>(null);
  const record = records.find(
    (row) =>
      row.request_id === params.get("request") &&
      (!params.get("operation") || row.operation === params.get("operation")),
  );
  const invalidDates = Boolean(from && to && from > to);
  const data = useMemo(
    () =>
      records.filter((row) => {
        const day = dateKey(new Date(row.created_at));
        return (
          (!operation || row.operation === operation) &&
          (!status || row.status === status) &&
          (!from || day >= from) &&
          (!to || day <= to) &&
          row.request_id.includes(search.trim().toLowerCase())
        );
      }),
    [records, operation, status, from, to, search],
  );
  const table = useTable({
    features,
    data,
    columns,
    initialState: {
      sorting: [{ id: "created_at", desc: true }],
      pagination: { pageIndex: 0, pageSize: 10 },
    },
  });
  const { pageIndex, pageSize } = table.store.state.pagination;
  const openRow = (row: Usage, element: HTMLElement | null) => {
    opener.current = element;
    setParams(
      { request: row.request_id, operation: row.operation },
      { replace: true },
    );
  };
  const closeRow = () => setParams({}, { replace: true });
  const reset = () => {
    setOperation("");
    setStatus("");
    setSearch("");
    setFrom("");
    setTo("");
    table.setPageIndex(0);
  };
  const filter = (update: (value: string) => void, value: string) => {
    update(value);
    table.setPageIndex(0);
  };
  return (
    <>
      <section
        className="panel ledger-panel"
        aria-label="Gateway usage records"
      >
        <div className="ledger-toolbar">
          <div className="panel-heading">
            <div>
              <h2>
                <ReceiptText size={17} /> Gateway operations
              </h2>
              <p>{count(data.length)} records</p>
            </div>
            <Button variant="ghost" onClick={reset}>
              <ListFilter size={15} /> Clear filters
            </Button>
          </div>
          <div className="filters">
            <label className="field search-field">
              Request ID
              <span className="input-icon">
                <Search size={16} />
                <input
                  placeholder="Search request ID"
                  value={search}
                  onChange={(e) => filter(setSearch, e.target.value)}
                />
              </span>
            </label>
            <label className="field">
              <span id="operation-label">Operation</span>
              <select
                aria-labelledby="operation-label"
                value={operation}
                onChange={(e) => filter(setOperation, e.target.value)}
              >
                <option value="">All operations</option>
                <option value="generate">Generate</option>
                <option value="embed">Embed</option>
              </select>
            </label>
            <label className="field">
              <span id="status-label">Status</span>
              <select
                aria-labelledby="status-label"
                value={status}
                onChange={(e) => filter(setStatus, e.target.value)}
              >
                <option value="">All statuses</option>
                <option value="completed">Completed</option>
                <option value="reserved">Reserved</option>
                <option value="failed">Failed</option>
                <option value="blocked">Blocked</option>
              </select>
            </label>
            <label className="field">
              From
              <input
                type="date"
                value={from}
                onChange={(e) => filter(setFrom, e.target.value)}
              />
            </label>
            <label className="field">
              To
              <input
                type="date"
                value={to}
                onChange={(e) => filter(setTo, e.target.value)}
              />
            </label>
          </div>
          {invalidDates && (
            <p className="form-error" role="alert">
              Choose an end date on or after the start date.
            </p>
          )}
        </div>
        {data.length ? (
          <>
            <div
              className="table-scroll"
              tabIndex={0}
              role="region"
              aria-label="Scrollable usage table"
            >
              <table className="ledger-table">
                <thead>
                  {table.getHeaderGroups().map((group) => (
                    <tr key={group.id}>
                      {group.headers.map((header) => {
                        const direction = header.column.getIsSorted();
                        const Arrow =
                          direction === "asc"
                            ? ArrowUp
                            : direction === "desc"
                              ? ArrowDown
                              : ArrowDownUp;
                        return (
                          <th
                            key={header.id}
                            aria-sort={
                              direction === "asc"
                                ? "ascending"
                                : direction === "desc"
                                  ? "descending"
                                  : "none"
                            }
                          >
                            <button
                              className="sort-button"
                              onClick={header.column.getToggleSortingHandler()}
                            >
                              <table.FlexRender header={header} />
                              <Arrow size={13} />
                            </button>
                          </th>
                        );
                      })}
                      <th aria-label="Row details" />
                    </tr>
                  ))}
                </thead>
                <tbody>
                  {table.getRowModel().rows.map((row) => {
                    const item = row.original;
                    return (
                      <tr
                        key={row.id}
                        onClick={(event) =>
                          openRow(
                            item,
                            event.currentTarget.querySelector("button"),
                          )
                        }
                      >
                        {row.getAllCells().map((cell) => (
                          <td key={cell.id}>
                            {cell.column.id === "request_id" ? (
                              <button
                                className="text-button mono request-link"
                                aria-label={
                                  "Open request " +
                                  shortId(item.request_id) +
                                  " " +
                                  item.operation
                                }
                                onClick={(event) => {
                                  event.stopPropagation();
                                  openRow(item, event.currentTarget);
                                }}
                              >
                                {shortId(item.request_id)}
                              </button>
                            ) : (
                              <table.FlexRender cell={cell} />
                            )}
                          </td>
                        ))}
                        <td>
                          <ChevronRight size={16} aria-hidden="true" />
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <div className="pagination">
              <span>
                Showing{" "}
                <b className="mono">
                  {pageIndex * pageSize + 1}–
                  {Math.min(data.length, (pageIndex + 1) * pageSize)}
                </b>{" "}
                of <b className="mono">{count(data.length)}</b>
              </span>
              <div>
                <Button
                  className="icon-button"
                  aria-label="Previous page"
                  disabled={!table.getCanPreviousPage()}
                  onClick={() => table.previousPage()}
                >
                  <ChevronLeft size={17} />
                </Button>
                <span className="mono" aria-label="Current page">
                  {pageIndex + 1} / {table.getPageCount()}
                </span>
                <Button
                  className="icon-button"
                  aria-label="Next page"
                  disabled={!table.getCanNextPage()}
                  onClick={() => table.nextPage()}
                >
                  <ChevronRight size={17} />
                </Button>
              </div>
            </div>
          </>
        ) : (
          <Empty
            icon={<Search />}
            title="No matching records"
            detail="Try a different request ID or clear the filters."
          >
            <Button onClick={reset}>Clear filters</Button>
          </Empty>
        )}
      </section>
      {params.has("request") && (
        <RequestDrawer
          record={record}
          close={closeRow}
          restoreFocus={() =>
            (opener.current ?? document.getElementById("main-content"))?.focus()
          }
        />
      )}
    </>
  );
}

function RequestDrawer({
  record,
  close,
  restoreFocus,
}: {
  record?: Usage;
  close: () => void;
  restoreFocus: () => void;
}) {
  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open) close();
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="overlay" />
        <Dialog.Content
          className="drawer"
          onCloseAutoFocus={(event) => {
            event.preventDefault();
            restoreFocus();
          }}
        >
          <div className="drawer-heading">
            <div>
              <Dialog.Title>Request details</Dialog.Title>
              <Dialog.Description>
                Usage, cost, and reservation history.
              </Dialog.Description>
            </div>
            <Dialog.Close asChild>
              <Button
                variant="ghost"
                className="icon-button"
                aria-label="Close request details"
              >
                <X size={20} />
              </Button>
            </Dialog.Close>
          </div>
          {!record ? (
            <Empty
              icon={<Search />}
              title="Request unavailable"
              detail="This request could not be found in the reporting dataset."
            />
          ) : (
            <div className="drawer-content">
              <div className="detail-id">
                <div>
                  <span className="muted">Request ID</span>
                  <p className="mono">{record.request_id}</p>
                </div>
                <CopyButton value={record.request_id} />
              </div>
              <div className="detail-summary">
                <Status value={record.status} />
                <span className="operation-tag capitalize">
                  {record.operation}
                </span>
                <span className="pill">{record.kind.toUpperCase()}</span>
              </div>
              <dl className="detail-list">
                <div>
                  <dt>Model</dt>
                  <dd className="mono">{record.model}</dd>
                </div>
                <div>
                  <dt>Created</dt>
                  <dd className="mono">
                    {new Date(record.created_at).toISOString()}
                  </dd>
                </div>
                <div>
                  <dt>Prompt tokens</dt>
                  <dd className="mono">{count(record.input_tokens)}</dd>
                </div>
                <div>
                  <dt>Completion tokens</dt>
                  <dd className="mono">{count(record.output_tokens)}</dd>
                </div>
                <div>
                  <dt>Thinking tokens</dt>
                  <dd className="mono">{count(record.thinking_tokens)}</dd>
                </div>
                <div>
                  <dt>Reserved cost</dt>
                  <dd className="mono">{money(record.reserved_cost, 6)}</dd>
                </div>
                <div>
                  <dt>Actual cost</dt>
                  <dd className="mono">{money(record.actual_cost, 6)}</dd>
                </div>
              </dl>
              <h3>Request lifecycle</h3>
              <ol className="timeline">
                <li>
                  <strong>Budget reserved</strong>
                  <small className="mono">
                    {new Date(record.created_at).toISOString()}
                  </small>
                </li>
                <li>
                  <strong>
                    {record.status === "reserved"
                      ? "Awaiting settlement"
                      : record.status === "failed"
                        ? "Reservation failed"
                        : record.status === "blocked"
                          ? "Request blocked"
                          : "Actual usage completed"}
                  </strong>
                  <small className="mono">
                    {record.finalized_at
                      ? new Date(record.finalized_at).toISOString()
                      : record.status === "reserved"
                        ? "In progress"
                        : "Timestamp unavailable"}
                  </small>
                </li>
              </ol>
            </div>
          )}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
