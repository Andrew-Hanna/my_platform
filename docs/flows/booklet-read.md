# Booklet read flow (B3b.0)

A student opens one unit of a booklet. The server checks access, issues a link that lasts 300 seconds, and streams the PDF inline and uncached. The viewer draws the pages on canvas, so there is no download or print control.

```mermaid
sequenceDiagram
    participant S as Student browser
    participant API as Backend
    participant ST as Private storage
    S->>API: POST /booklets/{id}/units/{unit}/read-link
    API->>API: Check active grant (or manager role)
    alt no access
        API-->>S: 403
    else access
        API-->>S: 200 {url, expires_in: 300}
    end
    S->>API: GET url (signed token)
    API->>API: Verify signature, user, unit, expiry, access
    alt expired or tampered or access removed
        API-->>S: 403
    else valid
        API->>ST: Read unit file_key
        ST-->>API: PDF bytes
        API-->>S: 200 application/pdf, inline, no-store
    end
    S->>S: Draw pages with PDF.js on canvas (no download or print)
```
