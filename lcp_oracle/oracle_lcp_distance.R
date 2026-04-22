args <- commandArgs(trailingOnly = TRUE)

parse_args <- function(args) {
  if (length(args) %% 2 != 0) {
    stop("Expected key-value pairs, e.g. --v V.csv --d D.csv --dnew Dnew.csv --alpha 0.1 --h 0.2 --out out.csv")
  }
  kv <- list()
  i <- 1
  while (i <= length(args)) {
    key <- args[[i]]
    val <- args[[i + 1]]
    kv[[key]] <- val
    i <- i + 2
  }
  kv
}

kv <- parse_args(args)

v_path <- kv[["--v"]]
d_path <- kv[["--d"]]
dnew_path <- kv[["--dnew"]]
alpha <- as.numeric(kv[["--alpha"]])
h <- as.numeric(kv[["--h"]])
out_path <- kv[["--out"]]

if (is.null(v_path) || is.null(d_path) || is.null(dnew_path) || is.null(out_path)) {
  stop("Missing required args: --v, --d, --dnew, --alpha, --h, --out")
}

if (!is.finite(alpha) || !(alpha > 0) || !(alpha < 1)) {
  stop("alpha must be in (0, 1)")
}

if (!is.finite(h) || !(h > 0)) {
  stop("h must be > 0")
}

suppressPackageStartupMessages(library(LCP))

V <- as.numeric(as.matrix(read.csv(v_path, header = FALSE)))
D <- as.matrix(read.csv(d_path, header = FALSE))
Dnew <- as.matrix(read.csv(dnew_path, header = FALSE))

if (!is.matrix(D) || nrow(D) != ncol(D)) {
  stop("D must be square (n x n)")
}

if (length(V) != nrow(D)) {
  stop("V and D dimension mismatch")
}

if (!is.matrix(Dnew) || ncol(Dnew) != nrow(D)) {
  stop("Dnew must have shape (m, n)")
}

# Match the reference example: sort by calibration scores and reorder distance matrices accordingly.
order1 <- order(V)
V_sorted <- V[order1]
D_sorted <- D[order1, order1]
Dnew_sorted <- Dnew[, order1, drop = FALSE]
DnewT_sorted <- t(Dnew_sorted)

myLCR <- LCPmodule$new(H = D_sorted, V = V_sorted, h = h, alpha = alpha, type = "distance")
myLCR$lower_idx()
myLCR$cumsum_unnormalized()
myLCR$LCP_construction(Hnew = Dnew_sorted, HnewT = DnewT_sorted)

write.table(myLCR$band_V, file = out_path, sep = ",", row.names = FALSE, col.names = FALSE)
