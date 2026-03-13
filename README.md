# PubMed and Expert API

This project provides a comprehensive API for searching biomedical research articles, concepts, authors, and experts. It leverages Elasticsearch to query data from multiple sources including PubMed, Semantic Scholar, and the National Provider Identifier (NPI) registry.

## Features & API Reference

The API is divided into several main components. Below is the mapping of endpoints to their implementation logic.

1.  **Scholar Search (`/new_scholar`)**:
    -   **Description**: Search for research articles using keywords or specific biomedical concepts (CUIs).
    -   **Controller**: `SearchArticles.get` in `main_api/controller.py`
    -   **Core Logic**: Calls `QUERY_CUI.search()` in `main_api/query.py`.
    -   **Capabilities**:
        -   Filter by procedure types (laboratory, therapeutic, diagnostic).
        -   Filter by publication year and h-index.
        -   Advanced weighting for title, author, abstract, and keyword matches.

2.  **Concept Search (`/new_concept`)**:
    -   **Description**: Map user queries to formal biomedical concepts (CUIs) and semantic types (TUIs).
    -   **Controller**: `SearchCuis.get` in `main_api/controller.py`
    -   **Core Logic**: Calls `QUERY_CUI.search_cui()` in `main_api/query.py`.
    -   **Capabilities**:
        -   Help users refine their search queries by suggesting more specific medical terms.

3.  **Author Search (`/author`)**:
    -   **Description**: Find authors based on name (first, middle, last) and NPI number.
    -   **Controller**: `SearchAuthors.get` in `main_api/controller.py`
    -   **Core Logic**: Calls `QUERY_CUI.search_by_authors()` in `main_api/query.py`, which integrates with `QUERY_PHYSICIAN.get_physician()` in `query_physician/physician.py`.
    -   **Capabilities**:
        -   Retrieve author metadata including parsed names and identifiers.
        -   Cross-reference with NPI registry data.

4.  **Expert Search (`/new_expert`)**:
    -   **Description**: Identify experts in specific fields based on their publication history.
    -   **Controller**: `SearchExpert.get` in `main_api/controller.py`
    -   **Core Logic**: Calls `QUERY_CUI.search_authors()` in `main_api/query.py`.
    -   **Capabilities**:
        -   Rank experts using sophisticated scoring algorithms.
        -   Link authors to their NPI records and clinical practice locations.

5.  **Physician Query (Internal/Support)**:
    -   **Description**: Detailed search for healthcare providers using NPI data.
    -   **Implementation**: `QueryPhysician` class in `query_physician/physician.py`.
    -   **Usage**: Primarily used by the Author and Expert search endpoints to enrich data with NPI and hospital affiliation details.
    -   **Capabilities**:
        -   Filter by location (city, state, zip), hospital affiliation, taxonomy/specialty, and organization.

## Architecture

The project is structured into two main modules:

*   **`main_api/`**: Contains the core API logic for articles, concepts, and experts.
    *   `controller.py`: Defines the API endpoints and request handling.
    *   `query.py`: Implements the complex Elasticsearch query logic for articles and authors.
    *   `get_npi.py`: specialized logic for matching authors to NPI records using name disambiguation and affiliation matching.
    *   `schema.py`: Marshmallow schemas for data validation and serialization.

*   **`query_physician/`**: Dedicated module for physician and NPI-specific queries.
    *   `physician.py`: Handles queries against the NPI, hospital, and taxonomy indices.
    *   `controller.py`: API endpoints for physician search.

## Prerequisites

*   **Python 3.8+**
*   **Elasticsearch**: A running Elasticsearch instance (configured with NPI, Taxonomy, Semantic Scholar, and Article indices).

### Required Python Packages

*   `flask`
*   `flask-restx`
*   `flask-jwt-extended`
*   `flask-apispec`
*   `elasticsearch`
*   `pandas`
*   `marshmallow`
*   `webargs`
*   `unidecode`

## Configuration

The application requires configuration files for Elasticsearch connection details.

1.  **`main_api/config.json`**:
    ```json
    {
      "es_server": "http://localhost:9200",
      "es_user": "user",
      "es_password": "password",
      "cui_index": "cui-index-name",
      "data_index": "article-index-name"
    }
    ```

2.  **`query_physician/config.json`**:
    ```json
    {
      "es_server": "http://localhost:9200",
      "es_user": "user",
      "es_password": "password",
      "npi_index": "npi-index-name",
      "hospital_index": "hospital-index-name",
      "taxonomy_index": "taxonomy-index-name"
    }
    ```

## Data Sources

*   **PubMed**: Primary source for research articles and abstracts.
*   **Semantic Scholar**: Used for author metadata, aliases, and citation graph data.
*   **NPI Registry (NPPES)**: Source for healthcare provider information in the US.
*   **UMLS**: Unified Medical Language System for concept mapping (CUIs/TUIs).
