
# Planned Extensions

The current pipeline provides a working foundation for collecting, classifying, scoring, and summarising news. The following extensions are planned to turn it into a more complete and professional market-intelligence solution.

These are planned improvements, not features that are already implemented.

## Roadmap

| Order | Planned extension | Technology | Value it adds |
|:---:|---|---|---|
| 1 | **Daily report generation** | Python | Converts pipeline results into a clear, date-based report that is easier to review and share. |
| 2 | **Email delivery** | Python SMTP | Automatically delivers reports to relevant recipients, reducing manual work and keeping stakeholders informed. |
| 3 | **Cloud data warehouse** | Snowflake | Provides centralised cloud storage for historical intelligence data, enabling shared access and future integration with reporting tools. |
| 4 | **Intelligence dashboard** | Power BI + Snowflake | Makes trends easier to explore through interactive visualisations of topics, sources, and relevance over time. |
| 5 | **Workflow automation** | Power Automate | Connects reports and insights to business processes, such as notifications, approvals, and distribution to relevant teams. |
| 6 | **Human feedback** | Python + database | Allows users to mark articles as useful or irrelevant, providing feedback to evaluate and improve relevance rules and classification. |
| 7 | **AI assistant integration** | MCP / Agent Development Kit (ADK) | Provides a conversational interface for querying collected intelligence and accessing pipeline capabilities through defined tools. |

## Why this architecture?

Each extension addresses a different part of the workflow:

- **Generate:** Python turns collected data into readable daily reports.
- **Deliver:** Email distributes reports automatically without requiring manual execution.
- **Store centrally:** Snowflake provides a cloud-based data layer when local SQLite storage is no longer sufficient.
- **Explore:** Power BI helps users investigate trends and compare sources, topics, and time periods.
- **Connect workflows:** Power Automate integrates intelligence outputs into existing business processes.
- **Improve:** Human feedback helps evaluate and refine the system's relevance.
- **Interact:** An MCP/ADK-based assistant makes the collected intelligence easier to query and use.

## Implementation approach

The extensions will be introduced incrementally, with each step tested before the next is added. The existing Python pipeline and SQLite database remain the foundation.

Snowflake is a planned extension, not an immediate requirement. SQLite is sufficient for the current prototype. A cloud warehouse becomes useful when centralised access, integration, or growing data needs justify the additional infrastructure.

The goal is not to add technologies for their own sake, but to build a coherent workflow from **news collection to useful, accessible business intelligence**.
