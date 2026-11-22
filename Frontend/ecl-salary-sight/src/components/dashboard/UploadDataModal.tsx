import { useState, useCallback, useEffect, useRef } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import {
  Upload,
  FileSpreadsheet,
  CheckCircle2,
  AlertCircle,
  AlertTriangle,
  Sparkles,
  Loader2,
  XCircle,
  RotateCw,
} from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { uploadSalary } from "@/lib/salaryApi";
import { usePrefersReducedMotion } from "@/lib/motion";

/** Fired on window after an upload that wrote rows (success or partial). */
export const UPLOAD_DONE_EVENT = "ecl:salary-uploaded";

type Phase = "idle" | "uploading" | "success" | "partial" | "error";

/** The API returns JSON errors; show their message, not the raw body. */
function readableError(err: unknown): string {
  const raw = err instanceof Error ? err.message : String(err ?? "");
  try {
    const body = JSON.parse(raw);
    const d = body?.detail ?? body;
    if (typeof d === "string") return d;
    if (typeof d?.message === "string") return d.message;
    if (typeof d?.error === "string") return d.error;
  } catch {
    // not JSON: use as is
  }
  if (raw === "Failed to fetch") return "Can't reach the server. Check that the backend is running, then try again.";
  return raw || "Something went wrong";
}

function fileSize(bytes: number): string {
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

const UploadDataModal = () => {
  const [isOpen, setIsOpen] = useState(false);
  const [phase, setPhase] = useState<Phase>("idle");
  const [isDragging, setIsDragging] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [errorMessage, setErrorMessage] = useState("");
  const [elapsed, setElapsed] = useState(0);
  const [uploadStats, setUploadStats] = useState({
    totalRows: 0,
    employees: 0,
    years: [] as string[],
    rejected: 0,
  });

  const fileInputRef = useRef<HTMLInputElement>(null);
  const autoClose = useRef<ReturnType<typeof setTimeout>>();
  const reduced = usePrefersReducedMotion();

  const resetState = useCallback(() => {
    clearTimeout(autoClose.current);
    setSelectedFile(null);
    setPhase("idle");
    setErrorMessage("");
    setUploadStats({ totalRows: 0, employees: 0, years: [], rejected: 0 });
  }, []);

  // Elapsed-time counter while the request is in flight (fetch has no upload progress).
  useEffect(() => {
    if (phase !== "uploading") return;
    setElapsed(0);
    const start = Date.now();
    const id = setInterval(() => setElapsed(Math.floor((Date.now() - start) / 1000)), 1000);
    return () => clearInterval(id);
  }, [phase]);

  useEffect(() => () => clearTimeout(autoClose.current), []);

  const validateFile = (file: File): { valid: boolean; error?: string } => {
    const validExtensions = [".xlsx", ".xls", ".csv"];
    const hasValidExtension = validExtensions.some((ext) =>
      file.name.toLowerCase().endsWith(ext)
    );

    if (!hasValidExtension) {
      return {
        valid: false,
        error: "Please upload a valid Excel (.xlsx, .xls) or CSV file",
      };
    }

    return { valid: true };
  };

  const processFile = useCallback(async (file: File) => {
    const validation = validateFile(file);
    if (!validation.valid) {
      toast.error("Invalid File", {
        description: validation.error,
        duration: 6000,
      });
      return;
    }

    clearTimeout(autoClose.current);
    setSelectedFile(file);
    setErrorMessage("");
    setPhase("uploading");

    try {
      const result = await uploadSalary(file);

      // Branch on the body's status, not on response.ok / the HTTP code:
      // a partial upload is HTTP 207, which is still "ok".
      const status = result?.status;
      if (status !== "success" && status !== "partial") {
        throw new Error(`Unexpected upload status: ${String(status)}`);
      }

      const totalRows = result?.total_rows_processed ?? 0;
      const employees = result?.employees_synced ?? 0;
      const years = Object.keys(result?.years_processed ?? {});
      const rejected = result?.rejected_count ?? 0;

      setUploadStats({ totalRows, employees, years, rejected });
      setPhase(status);
      window.dispatchEvent(new Event(UPLOAD_DONE_EVENT));

      if (status === "partial") {
        toast.warning("Upload Incomplete", {
          description: `${rejected} row${rejected !== 1 ? 's were' : ' was'} rejected and NOT saved • ${totalRows} rows processed. Fix the rejected rows and re-upload.`,
          duration: 20000,
        });
        // No auto close: the user has to see that rows are missing.
        return;
      }

      toast.success("Upload Successful!", {
        description: `Synced ${employees} employee${employees !== 1 ? 's' : ''} across ${years.length} year${years.length !== 1 ? 's' : ''} (${years.join(", ")}) • ${totalRows} total rows processed`,
        duration: 12000,
      });

      // Auto close after success
      autoClose.current = setTimeout(() => {
        setIsOpen(false);
        resetState();
      }, 5000);
    } catch (err: unknown) {
      console.error("Upload failed:", err);
      const message = readableError(err);
      setErrorMessage(message);
      setPhase("error");
      toast.error("Upload Failed", {
        description: message,
        duration: 10000,
      });
    }
  }, [resetState]);

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      processFile(file);
    }
    // Reset input
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);

    const file = e.dataTransfer.files?.[0];
    if (file) {
      processFile(file);
    }
  };

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
  };

  const handleOpenChange = (open: boolean) => {
    // The request keeps running if the dialog closes, so keep it open until it finishes.
    if (!open && phase === "uploading") return;
    setIsOpen(open);
    if (!open) {
      resetState();
    }
  };

  const fade = reduced
    ? {}
    : {
        initial: { opacity: 0, y: 6 },
        animate: { opacity: 1, y: 0, transition: { duration: 0.25, ease: "easeOut" as const } },
        exit: { opacity: 0, transition: { duration: 0.15 } },
      };

  const header = {
    idle: {
      icon: <FileSpreadsheet className="w-5 h-5 text-primary" />,
      box: "bg-primary/10",
      title: "Upload Salary Dataset",
      sub: "Upload your salary data in Excel or CSV format",
    },
    uploading: {
      icon: <Loader2 className="w-5 h-5 text-primary motion-safe:animate-spin" />,
      box: "bg-primary/10",
      title: "Uploading…",
      sub: "", // the file card below shows the name
    },
    success: {
      icon: <CheckCircle2 className="w-5 h-5 text-green-600 dark:text-green-400" />,
      box: "bg-green-100 dark:bg-green-900/30",
      title: "Upload Complete",
      sub: "",
    },
    partial: {
      icon: <AlertTriangle className="w-5 h-5 text-amber-600 dark:text-amber-400" />,
      box: "bg-amber-100 dark:bg-amber-900/30",
      title: "Upload Incomplete",
      sub: "",
    },
    error: {
      icon: <XCircle className="w-5 h-5 text-destructive" />,
      box: "bg-destructive/10",
      title: "Upload Failed",
      sub: selectedFile?.name ?? "",
    },
  }[phase];

  return (
    <Dialog open={isOpen} onOpenChange={handleOpenChange}>
      <DialogTrigger asChild>
        <button className="px-4 py-2 text-sm font-medium rounded-lg flex items-center gap-2 text-muted-foreground hover:text-foreground hover:bg-muted transition-colors duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
          <Upload className="w-4 h-4" />
          Upload Data
        </button>
      </DialogTrigger>

      <DialogContent
        // Hide the built-in close button while uploading (closing is blocked then).
        className={`sm:max-w-lg ${phase === "uploading" ? "[&>button.absolute]:hidden" : ""}`}
        onInteractOutside={(e) => phase === "uploading" && e.preventDefault()}
        onEscapeKeyDown={(e) => phase === "uploading" && e.preventDefault()}
      >
        <DialogHeader className="space-y-2 pb-2">
          <DialogTitle className="flex items-center gap-2.5 text-xl">
            <div className={`p-2 rounded-lg ${header.box}`}>{header.icon}</div>
            {header.title}
          </DialogTitle>
          <DialogDescription className={header.sub ? "truncate" : "sr-only"}>
            {header.sub || header.title}
          </DialogDescription>
        </DialogHeader>

        <AnimatePresence mode="wait" initial={false}>
          <motion.div key={phase} {...fade}>
            {phase === "uploading" && selectedFile && (
              <UploadingState file={selectedFile} elapsed={elapsed} />
            )}

            {phase === "error" && (
              <div className="py-6 space-y-5 text-center" role="alert">
                <div className="w-16 h-16 mx-auto rounded-full bg-destructive/10 flex items-center justify-center">
                  <XCircle className="w-8 h-8 text-destructive" />
                </div>
                <p className="text-sm text-muted-foreground max-w-sm mx-auto break-words">{errorMessage}</p>
                <div className="flex justify-center gap-2">
                  <Button variant="outline" className="gap-2" onClick={resetState}>
                    <RotateCw className="w-4 h-4" /> Try again
                  </Button>
                </div>
              </div>
            )}

            {(phase === "success" || phase === "partial") && (
              <div className="py-4 space-y-6">
                {phase === "partial" ? (
                  <div className="text-center">
                    <div className="w-16 h-16 mx-auto mb-4 bg-gradient-to-br from-amber-400 to-amber-600 rounded-full flex items-center justify-center shadow-sm">
                      <AlertTriangle className="w-8 h-8 text-white" />
                    </div>
                    <h3 className="text-xl font-semibold tracking-tight mb-2">
                      {uploadStats.rejected.toLocaleString("en-IN")} row{uploadStats.rejected !== 1 ? "s" : ""} rejected
                    </h3>
                    <p className="text-sm text-muted-foreground leading-relaxed max-w-sm mx-auto">
                      The rejected rows were NOT saved. The other rows were saved. Fix the
                      rejected rows and re-upload the file; re-uploading is safe.
                    </p>
                  </div>
                ) : (
                  <div className="text-center">
                    <div className="w-16 h-16 mx-auto mb-4 bg-gradient-to-br from-green-400 to-green-600 rounded-full flex items-center justify-center shadow-sm">
                      <CheckCircle2 className="w-8 h-8 text-white" />
                    </div>
                    <h3 className="text-xl font-semibold tracking-tight mb-2">
                      Successfully Uploaded!
                    </h3>
                    <p className="text-sm text-muted-foreground">
                      Your salary data has been processed and saved to the database
                    </p>
                  </div>
                )}

                <div className="bg-gradient-to-br from-primary/5 to-primary/10 rounded-xl p-4 space-y-2 border border-primary/20">
                  <div className="flex items-center gap-2 px-1 pb-1">
                    <Sparkles className="w-4 h-4 text-primary" />
                    <span className="text-sm font-semibold text-primary">Upload Summary</span>
                  </div>

                  <SummaryRow label="Total Records" value={uploadStats.totalRows.toLocaleString("en-IN")} />
                  {phase === "partial" && (
                    <div className="flex justify-between items-center px-3 py-2.5 bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-900/50 rounded-lg">
                      <span className="text-sm font-medium text-amber-800 dark:text-amber-300">
                        Rejected Rows (not saved)
                      </span>
                      <span className="text-base font-bold tabular-nums text-amber-700 dark:text-amber-300">
                        {uploadStats.rejected.toLocaleString("en-IN")}
                      </span>
                    </div>
                  )}
                  <SummaryRow label="Employees Synced" value={uploadStats.employees.toLocaleString("en-IN")} />
                  {uploadStats.years.length > 0 && (
                    <div className="flex justify-between items-center px-3 py-2.5 bg-background/80 rounded-lg">
                      <span className="text-sm font-medium text-muted-foreground">Years Processed</span>
                      <div className="flex gap-1.5">
                        {uploadStats.years.map((year) => (
                          <span
                            key={year}
                            className="px-2.5 py-0.5 text-sm font-semibold bg-primary/20 text-primary rounded-md tabular-nums"
                          >
                            {year}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            )}

            {phase === "idle" && (
              <div className="space-y-5 py-2">
                {/* Drag & Drop Zone */}
                <div
                  role="button"
                  tabIndex={0}
                  aria-label="Choose a salary file to upload"
                  onDragOver={handleDragOver}
                  onDragLeave={handleDragLeave}
                  onDrop={handleDrop}
                  onClick={() => fileInputRef.current?.click()}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      fileInputRef.current?.click();
                    }
                  }}
                  className={`
                    relative border-2 border-dashed rounded-2xl p-8 text-center cursor-pointer transition-colors duration-200
                    focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2
                    ${
                      isDragging
                        ? "border-primary bg-primary/10"
                        : "border-border hover:border-primary/50 hover:bg-muted/30"
                    }
                  `}
                >
                  <div className="relative z-10">
                    <div className={`w-14 h-14 mx-auto mb-4 rounded-2xl flex items-center justify-center transition-colors duration-200 ${
                      isDragging
                        ? "bg-primary/20"
                        : "bg-muted"
                    }`}>
                      <Upload
                        className={`w-7 h-7 transition-colors duration-200 ${
                          isDragging ? "text-primary" : "text-muted-foreground"
                        }`}
                      />
                    </div>

                    <p className="font-semibold text-base mb-1">
                      {isDragging ? "Drop your file here" : "Drag & drop your file"}
                    </p>
                    <p className="text-sm text-muted-foreground mb-4">
                      or click to browse from your computer
                    </p>

                    <div className="flex justify-center gap-2 flex-wrap mb-3">
                      {[
                        { ext: ".xlsx", label: "Excel" },
                        { ext: ".xls", label: "Excel Legacy" },
                        { ext: ".csv", label: "CSV" }
                      ].map(({ ext, label }) => (
                        <span
                          key={ext}
                          className="px-3 py-1 text-xs bg-primary/10 text-primary rounded-lg font-medium border border-primary/20"
                        >
                          {label} ({ext})
                        </span>
                      ))}
                    </div>

                    <p className="text-xs text-muted-foreground/70">
                      No size limit
                    </p>
                  </div>
                </div>

                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".xlsx,.xls,.csv"
                  className="hidden"
                  onChange={handleFileSelect}
                />

                {/* Required Columns Info */}
                <div className="bg-blue-50/50 dark:bg-blue-950/20 border border-blue-200/60 dark:border-blue-900/50 rounded-xl p-4">
                  <div className="flex gap-3">
                    <div className="p-2 bg-blue-100 dark:bg-blue-900/40 rounded-lg h-fit">
                      <AlertCircle className="w-5 h-5 text-blue-600 dark:text-blue-400" />
                    </div>
                    <div className="flex-1">
                      <p className="text-sm font-semibold text-blue-900 dark:text-blue-100 mb-2">
                        Required Columns
                      </p>
                      <div className="flex flex-wrap gap-1.5">
                        {[
                          "Employee Code",
                          "Name",
                          "Department",
                          "Colliery Area",
                          "Month",
                          "Net",
                        ].map((col) => (
                          <span
                            key={col}
                            className="px-2.5 py-1 text-xs bg-white dark:bg-slate-900 border border-blue-200/60 dark:border-blue-800/60 rounded-md text-blue-700 dark:text-blue-300 font-semibold"
                          >
                            {col}
                          </span>
                        ))}
                      </div>
                      <p className="text-xs text-blue-600/70 dark:text-blue-400/70 mt-2">
                        Make sure your file contains all these columns with exact names
                      </p>
                    </div>
                  </div>
                </div>
              </div>
            )}
          </motion.div>
        </AnimatePresence>
      </DialogContent>
    </Dialog>
  );
};

const SummaryRow = ({ label, value }: { label: string; value: string }) => (
  <div className="flex justify-between items-center px-3 py-2.5 bg-background/80 rounded-lg">
    <span className="text-sm font-medium text-muted-foreground">{label}</span>
    <span className="text-base font-bold tabular-nums text-foreground">{value}</span>
  </div>
);

/** In-flight state: file, indeterminate bar, elapsed time. No fake step list. */
const UploadingState = ({ file, elapsed }: { file: File; elapsed: number }) => (
  <div className="py-6 space-y-5" aria-live="polite">
    <div className="flex items-center gap-3 rounded-xl border border-border bg-muted/30 p-3">
      <div className="p-2 bg-primary/10 rounded-lg">
        <FileSpreadsheet className="w-5 h-5 text-primary" />
      </div>
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-medium">{file.name}</p>
        <p className="text-xs text-muted-foreground">{fileSize(file.size)}</p>
      </div>
      <Loader2 className="w-5 h-5 text-primary shrink-0 motion-safe:animate-spin" aria-hidden="true" />
    </div>
    <div>
      <div
        className="h-1.5 w-full overflow-hidden rounded-full bg-primary/10"
        role="progressbar"
        aria-label="Uploading and processing"
        aria-busy="true"
      >
        <div className="h-full w-full rounded-full bg-[linear-gradient(90deg,transparent,hsl(var(--primary)),transparent)] bg-[length:50%_100%] bg-no-repeat motion-safe:animate-shimmer motion-reduce:bg-primary/40 motion-reduce:bg-none" />
      </div>
      <div className="mt-2 flex justify-between text-xs text-muted-foreground">
        <span>Uploading and processing on the server…</span>
        <span className="tabular-nums">{elapsed}s</span>
      </div>
    </div>
    <p className="text-xs text-muted-foreground text-center">
      Keep this window open. A full month usually takes under a minute.
    </p>
  </div>
);

export default UploadDataModal;
