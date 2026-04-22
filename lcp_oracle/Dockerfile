FROM rocker/r-ver:4.3.2

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Install R package dependencies via CRAN (reliable for this base image).
RUN R -q -e "install.packages(c('Rcpp','RcppArmadillo','R6'), repos='https://cloud.r-project.org')"

# Install the reference R package shipped in this repository.
COPY LCP-main /opt/LCP-main
RUN find /opt/LCP-main/src -maxdepth 1 -type f \( -name '*.o' -o -name '*.so' -o -name '*.dll' -o -name '*.a' \) -delete
RUN R CMD INSTALL /opt/LCP-main

COPY BachelorarbeitEZ/lcp_oracle/oracle_lcp_distance.R /opt/oracle/oracle_lcp_distance.R

ENTRYPOINT ["Rscript", "/opt/oracle/oracle_lcp_distance.R"]
