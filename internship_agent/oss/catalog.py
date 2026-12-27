"""Curated, source-verified paid open-source opportunities.

All facts below were checked against official program pages on 2026-12-25.
Programs change dates and stipends: each item carries ``verified_on`` and a
link to the official page, and the UI says "verify before applying".
"""
from __future__ import annotations

from ..models import OssOpportunity

VERIFIED_ON = "2026-12-25"
_ALL_LEARNING = [
    "ML/AI research",
    "backend/APIs",
    "data engineering",
    "cloud/DevOps",
    "security/privacy",
    "systems/C++",
]
_ALL_DOMAINS = [
    "AI/ML tools",
    "developer tools",
    "data & analytics",
    "databases/infra",
    "security/privacy",
    "science/health/social good",
    "web/full-stack",
]


def curated_catalog() -> list[OssOpportunity]:
    """Return a fresh list of curated paid open-source opportunities."""
    return [
        OssOpportunity(
            id="gsoc-2027",
            kind="mentorship",
            title="Google Summer of Code 2027",
            org="Google Open Source",
            url="https://developers.google.com/open-source/gsoc/timeline",
            apply_url="https://summerofcode.withgoogle.com/",
            description=(
                "Work for 12 weeks on an open-source project under mentors from an accepted "
                "organization. Projects range from 90 to 350 hours and cover AI/ML, backend, "
                "systems, data, security, and web. Contributors submit proposals to accepted orgs."
            ),
            pay_text=(
                "India stipends: $750 (small) / $1,500 (medium) / $3,000 (large) by project size. "
                "Paid 45% on Jul 10 and 55% on Aug 31, 2027."
            ),
            pay_kind="guaranteed",
            pay_usd_est=1500.0,
            pay_currency="USD",
            pay_original=1500.0,
            pay_original_text="$1,500 (medium-tier India estimate)",
            pay_basis="range",
            pace="cohort",
            intensity="part_time",
            weekly_hours="12 weeks; 90 / 175 / 350-hour projects",
            remote=True,
            india_eligible="yes",
            student_ok=True,
            experience_required=False,
            availability="upcoming",
            deadline="2027-03-30",
            deadline_text="Contributor applications Mar 15–30, 2027; accepted Apr 29, 2027",
            timeline=(
                "Org applications Jan 18–Feb 2, 2027; accepted orgs Feb 18; contributor "
                "applications Mar 15–30, 2027; project starts after acceptance"
            ),
            skills=["Python", "Java", "C++", "JavaScript", "TypeScript", "ML/AI", "SQL", "Linux"],
            learning=list(_ALL_LEARNING),
            domains=list(_ALL_DOMAINS),
            requirements=[
                "18+ and eligible to work in your country of residence",
                "Student or open-source beginner; not accepted into GSoC more than once",
                "Up to 2 proposals; AI-written proposals may be rejected",
                "Not in a country subject to U.S. embargo",
            ],
            caveats=[
                "$1,500 USD is the medium-tier India stipend estimate used for ranking "
                "(range $750 small / $3,000 large by project size); selection is competitive "
                "and payment depends on completing the program",
            ],
            source="curated",
            verified_on=VERIFIED_ON,
        ),
        OssOpportunity(
            id="lfx-spring-2027",
            kind="mentorship",
            title="LFX Mentorship — Spring 2027",
            org="The Linux Foundation",
            url="https://mentorship.lfx.linuxfoundation.org/",
            apply_url="https://mentorship.lfx.linuxfoundation.org/programs",
            description=(
                "Mentored 12-week open-source contribution terms across Linux Foundation "
                "projects and foundations (CNCF, RISC-V, OpenSSF, Hyperledger and more). "
                "Browse open projects, apply to up to 3, and work with assigned mentors."
            ),
            pay_text="Stipend varies by program — LFX says many programs offer a stipend; 12-week term",
            pay_kind="varies",
            pay_usd_est=None,
            pace="cohort",
            intensity="part_time",
            weekly_hours="12-week term (Mar 1 – May 31, 2027)",
            remote=True,
            india_eligible="yes",
            student_ok=True,
            experience_required=False,
            availability="upcoming",
            deadline="2027-02-07",
            deadline_text="Applications Jan 8 – Feb 7, 2027; term Mar 1 – May 31, 2027",
            timeline="Spring 2027 applications Jan 8 – Feb 7, 2027; term Mar 1 – May 31, 2027",
            skills=["Python", "Go", "C++", "C", "Linux", "Kubernetes", "Cloud", "Git"],
            learning=list(_ALL_LEARNING),
            domains=list(_ALL_DOMAINS),
            requirements=[
                "18 or older",
                "Up to 3 applications at a time",
                "May only enter one LFX mentorship program in your career",
                "Prior open-source experience is not required",
                "Stipend amount varies by program — verify on the project page",
            ],
            source="curated",
            verified_on=VERIFIED_ON,
        ),
        OssOpportunity(
            id="lfx-rv-sparse-pytorch-2027",
            kind="mentorship",
            title="LFX: Vectorized SpGEMM for PyTorch on RISC-V (RV-Sparse)",
            org="LFX Mentorship · RISC-V International",
            url=(
                "https://mentorship.lfx.linuxfoundation.org/project/"
                "adding-vectorized-spgemm-support-in-pytorch-for-risc-v-via-the-rv-sparse-library"
            ),
            apply_url=(
                "https://mentorship.lfx.linuxfoundation.org/project/"
                "adding-vectorized-spgemm-support-in-pytorch-for-risc-v-via-the-rv-sparse-library"
            ),
            description=(
                "Implement/evaluate cache-aware tiling and matrix reordering for sparse SpGEMM "
                "in RV-Sparse, then integrate the best kernel into PyTorch as a RISC-V CPU backend "
                "for CSR sparse matmul and benchmark on a GNN workload. Touches PyTorch, C, "
                "RISC-V vector assembly, and performance engineering."
            ),
            pay_text="Stipend varies by program — confirm on LFX project page (12-week term)",
            pay_kind="varies",
            pay_usd_est=None,
            pace="cohort",
            intensity="part_time",
            weekly_hours="12 weeks (Mar 1 – May 31, 2027)",
            remote=True,
            india_eligible="yes",
            student_ok=True,
            experience_required=False,
            availability="upcoming",
            deadline="2027-02-07",
            deadline_text="Applications Jan 8 – Feb 7, 2027; term Mar 1 – May 31, 2027",
            timeline="Spring 2027: applications Jan 8 – Feb 7, 2027; term Mar 1 – May 31, 2027",
            skills=["Python", "C", "C++", "PyTorch", "RISC-V", "Linux", "Git", "Research"],
            learning=["ML/AI research", "systems/C++"],
            domains=["AI/ML tools", "developer tools"],
            requirements=[
                "C / RISC-V vector assembly; PyTorch and Linux/Git",
                "RISC-V International project via LFX Mentorship Spring 2027",
                "Apply Jan 8 – Feb 7, 2027; only one LFX mentorship in your career",
                "Stipend varies by program — verify on project page before applying",
            ],
            source="curated",
            verified_on=VERIFIED_ON,
        ),
        OssOpportunity(
            id="lfx-chiplet-nucleusrv-2027",
            kind="mentorship",
            title="LFX: Chiplet Integration of NucleusRV with SRAM over CHIPS AIB",
            org="LFX Mentorship · RISC-V International",
            url=(
                "https://mentorship.lfx.linuxfoundation.org/project/"
                "chiplet-integration-of-nucleusrv-with-sram-over-chips-alliance-aib"
            ),
            apply_url=(
                "https://mentorship.lfx.linuxfoundation.org/project/"
                "chiplet-integration-of-nucleusrv-with-sram-over-chips-alliance-aib"
            ),
            description=(
                "Build an open-source example of a 32-bit 5-stage RISC-V core and SRAM "
                "communicating over a chiplet interconnect (CHIPS Alliance AIB). Uses Chisel/"
                "Scala, Verilator, Python test automation, Git/Linux and computer architecture."
            ),
            pay_text="Stipend varies by program — confirm on LFX project page (12-week term)",
            pay_kind="varies",
            pay_usd_est=None,
            pace="cohort",
            intensity="part_time",
            weekly_hours="12 weeks (Mar 1 – May 31, 2027)",
            remote=True,
            india_eligible="yes",
            student_ok=True,
            experience_required=False,
            availability="upcoming",
            deadline="2027-02-07",
            deadline_text="Applications Jan 8 – Feb 7, 2027; term Mar 1 – May 31, 2027",
            timeline="Spring 2027: applications Jan 8 – Feb 7, 2027; term Mar 1 – May 31, 2027",
            skills=["Python", "Scala", "Chisel", "Verilator", "Linux", "Git", "Embedded"],
            learning=["systems/C++", "backend/APIs"],
            domains=["developer tools"],
            requirements=[
                "Computer architecture, digital logic, Chisel/Scala basics",
                "Python scripting and Linux command line; Verilator",
                "Apply Jan 8 – Feb 7, 2027; only one LFX mentorship in your career",
                "Stipend varies by program — verify on project page before applying",
            ],
            source="curated",
            verified_on=VERIFIED_ON,
        ),
        OssOpportunity(
            id="mlh-fellowship-open-source-spring-2027",
            kind="fellowship",
            title="MLH Fellowship — Open Source Track (Spring 2027)",
            org="Major League Hacking",
            url="https://fellowship.mlh.io/programs/open-source",
            apply_url="https://fellowship.mlh.io/programs/open-source",
            description=(
                "Fully remote 12-week internship alternative: contribute to open-source "
                "projects used by companies, with pod peers and expert mentors. Spring 2027 "
                "batch runs Jan 25 – Apr 16, 2027, 20 hours/week (Mon/Wed/Fri)."
            ),
            pay_text="Educational stipend offered during select programs only — not guaranteed",
            pay_kind="select",
            pay_usd_est=None,
            pace="cohort",
            intensity="part_time",
            weekly_hours="20 h/week for 12 weeks (Jan 25 – Apr 16, 2027)",
            remote=True,
            india_eligible="yes",
            student_ok=True,
            experience_required=False,
            availability="open",
            deadline=None,
            deadline_text="Rolling applications — Spring 2027 batch starts Jan 25, 2027; apply early",
            timeline="Spring 2027 batch: Jan 25 – Apr 16, 2027 · 20 h/week · remote",
            skills=["Python", "JavaScript", "TypeScript", "Git", "Linux", "Backend"],
            learning=list(_ALL_LEARNING),
            domains=["developer tools", "web/full-stack", "AI/ML tools"],
            requirements=[
                "18+; open to students and non-students",
                "20 h/week for 12 weeks — slightly above a 10–20 h/week break target",
                "Must be online during ET/PT/GMT/IST business hours",
                "Stipend only during select programs — confirm before enrolling",
            ],
            source="curated",
            verified_on=VERIFIED_ON,
        ),
        OssOpportunity(
            id="outreachy-may-2027",
            kind="fellowship",
            title="Outreachy — May 2027 cohort",
            org="Software Freedom Conservancy",
            url="https://www.outreachy.org/apply/",
            apply_url="https://www.outreachy.org/apply/",
            description=(
                "Paid, remote 12-week open-source internship for people who face "
                "under-representation, systemic bias or discrimination in tech. Interns work "
                "30 h/week with mentors on open-source projects. "
                "Eligibility criteria: you must face under-representation, systemic bias or "
                "discrimination in tech in your country; be 18+ by the cohort start; be "
                "accepted as an Outreachy intern only once; students need 42 consecutive days "
                "free from school/exams during the internship; and you cannot keep a full-time "
                "job during the internship. India-based applicants are eligible if they meet "
                "these criteria — confirm the current cohort rules on outreachy.org."
            ),
            pay_text="$7,000 USD total stipend, paid in installments; remote 12-week internship",
            pay_kind="guaranteed",
            pay_usd_est=7000.0,
            pace="cohort",
            intensity="full_time",
            weekly_hours="30 h/week for 12 weeks (full-time)",
            remote=True,
            india_eligible="conditional",
            student_ok=True,
            experience_required=False,
            availability="tba",
            deadline=None,
            deadline_text="May 2027 cohort — dates TBA; site is seeking sponsors (applications usually early 2027)",
            timeline="May–Aug 2027 cohort (expected); remote; 30 h/week",
            skills=["Python", "JavaScript", "C", "Git", "Linux", "Research"],
            learning=list(_ALL_LEARNING),
            domains=["developer tools", "web/full-stack", "science/health/social good"],
            requirements=[
                "Eligibility: people facing under-representation, systemic bias or discrimination in tech in their country — check the current cohort criteria on outreachy.org",
                "18+ by cohort start; may be accepted as an Outreachy intern only once",
                "Full-time 30 h/week for 12 weeks — above the 10–20 h/week break target",
                "Students need 42 consecutive days free from school and exams during the internship",
                "Cannot keep a full-time job during the internship",
            ],
            caveats=[
                "Selection is competitive and conditional on the eligibility criteria above; "
                "stipend is paid only if accepted and the internship is completed",
            ],
            source="curated",
            verified_on=VERIFIED_ON,
        ),
        OssOpportunity(
            id="summer-of-bitcoin-2027",
            kind="mentorship",
            title="Summer of Bitcoin 2027",
            org="Summer of Bitcoin",
            url="https://www.summerofbitcoin.org/",
            apply_url="https://www.summerofbitcoin.org/",
            description=(
                "Global online summer internship introducing university students to Bitcoin "
                "open-source development and design with mentors, ending with contributions to "
                "Bitcoin projects. 2026 applications ran Feb 1–15, 2026."
            ),
            pay_text="Bitcoin stipend (amount not published on site); 2027 dates TBA",
            pay_kind="varies",
            pay_usd_est=None,
            pace="cohort",
            intensity="unknown",
            weekly_hours="Summer program; time commitment varies by project",
            remote=True,
            india_eligible="yes",
            student_ok=True,
            experience_required=False,
            availability="tba",
            deadline=None,
            deadline_text="2027 applications TBA (2026 window: Feb 1–15, 2026; now closed)",
            timeline="Global online summer program with screening, learning, proposal and contribution phases",
            skills=["C++", "Python", "JavaScript", "Git", "Linux", "Security"],
            learning=["systems/C++", "security/privacy", "backend/APIs"],
            domains=["developer tools", "security/privacy", "web/full-stack"],
            requirements=[
                "Enrolled university or high-school student",
                "2027 dates TBA — 2026 applications closed Feb 15, 2026",
                "Stipend paid in bitcoin; amount not published on the site",
                "Not focused on ML/AI or data engineering — best if you want Bitcoin/systems",
            ],
            source="curated",
            verified_on=VERIFIED_ON,
        ),
        OssOpportunity(
            id="c4gt-dmp-2027",
            kind="mentorship",
            title="C4GT Dedicated Mentoring Program 2027",
            org="Code for GoodTech (C4GT)",
            url="https://www.codeforgoodtech.in/dedicated-mentoring-program",
            apply_url="https://www.codeforgoodtech.in/dedicated-mentoring-program",
            description=(
                "India-focused 3-month structured program: selected contributors work 1:1 with "
                "industry mentors on population-scale Digital Public Goods and Tech-for-Good "
                "projects (Java/Spring, Python, MySQL, JS, ML/AI, DPI platforms), with milestone "
                "reviews and a stipend on successful completion."
            ),
            pay_text="₹1,00,000 stipend on successful completion (2026 program); 3 months, 1:1 mentor",
            pay_kind="guaranteed",
            # 2026 stipend ₹1,00,000 ÷ offline 88 INR/USD reference rate.
            pay_usd_est=1136.36,
            pay_currency="INR",
            pay_original=100000.0,
            pay_original_text="₹1,00,000",
            pay_basis="fixed",
            pace="cohort",
            intensity="unknown",
            weekly_hours="3-month program with milestone reviews; check weekly commitment",
            remote=True,
            india_eligible="yes",
            student_ok=True,
            experience_required=False,
            availability="tba",
            deadline=None,
            deadline_text="2027 cohort TBA — DMP 2026 applications are closed",
            timeline="3-month DMP cohort (2027 dates TBA); 2026 program included 14 orgs / 40 contributors",
            skills=["Python", "Java", "SQL", "JavaScript", "TypeScript", "ML/AI", "Backend"],
            learning=["ML/AI research", "backend/APIs", "data engineering", "cloud/DevOps"],
            domains=["science/health/social good", "AI/ML tools", "data & analytics", "web/full-stack"],
            requirements=[
                "Students and young professionals; India-focused Digital Public Goods ecosystem",
                "2027 dates TBA — watch the site and build a contribution record now",
                "C4GT paid bounties (₹20,000) are currently limited to ex-DMP / ex-Sprint contributors (2024 & 2025), not new applicants",
                "Preparation path: contribute to C4GT Open Community projects year-round",
            ],
            caveats=[
                "₹1,00,000 is the 2026 stipend paid on successful completion; 2027 cohort dates and "
                "selection are not confirmed — selection is competitive",
            ],
            source="curated",
            verified_on=VERIFIED_ON,
        ),
        OssOpportunity(
            id="foss-hack-2027",
            kind="hackathon",
            title="FOSS Hack 2027",
            org="FOSS United",
            url="https://fossunited.org/fosshack/2027",
            apply_url="https://fossunited.org/fosshack/2027",
            description=(
                "India's largest open-source hackathon, a month-long hybrid event: build a new "
                "open-source project or contribute to an existing one. 2026 edition had 5,430 "
                "participants and 800 projects; 2027 has a ₹5,00,000 prize pool."
            ),
            pay_text="₹5,00,000 total prize pool (competitive; not guaranteed)",
            pay_kind="prize",
            # ₹5,00,000 prize pool ÷ offline 88 INR/USD reference rate.
            pay_usd_est=5681.82,
            pay_currency="INR",
            pay_original=500000.0,
            pay_original_text="₹5,00,000",
            pay_basis="pool",
            pace="cohort",
            intensity="flexible",
            weekly_hours="Month-long event, Feb 1–28, 2027; work at your own pace",
            remote=True,
            india_eligible="yes",
            student_ok=True,
            experience_required=False,
            availability="upcoming",
            deadline="2027-02-28",
            deadline_text="Registrations open Jan 15, 2027; register by Feb 15; final submission Feb 28",
            timeline="Feb 1–28, 2027 · hybrid in India (remote participation possible) · final submission Feb 28",
            skills=["Python", "Java", "C++", "JavaScript", "TypeScript", "Git", "SQL", "ML/AI"],
            learning=list(_ALL_LEARNING),
            domains=list(_ALL_DOMAINS),
            requirements=[
                "Students, professionals and communities welcome",
                "Build a new open-source project or contribute to an existing project",
                "Hybrid event based in India — remote participation is possible",
                "Prize pool is shared among winners; not a guaranteed stipend",
            ],
            caveats=[
                "₹5,00,000 is a shared prize pool for winners, not a per-participant payout; "
                "dates and rules can change — verify on the official page",
            ],
            source="curated",
            verified_on=VERIFIED_ON,
        ),
        OssOpportunity(
            id="nlnet-ngi-zero",
            kind="sponsored_project",
            title="NLnet NGI Zero grants (next deadline Jan 3, 2027)",
            org="NLnet Foundation",
            url="https://nlnet.nl/propose/",
            apply_url="https://nlnet.nl/propose/",
            description=(
                "Project grants for technical development of free/libre/open-source software "
                "and hardware across internet, security/privacy, data, geospatial and cloud "
                "themes. Anyone including individuals can apply; open-source licence required."
            ),
            pay_text="Project grant — amount depends on fund/scope; paid to develop open-source project",
            pay_kind="varies",
            pay_usd_est=None,
            pace="project",
            intensity="flexible",
            weekly_hours="Self-paced project; apply with a proposal",
            remote=True,
            india_eligible="check",
            student_ok=True,
            experience_required=True,
            availability="open",
            deadline="2027-01-03",
            deadline_text="Next deadline Jan 3, 2027, 12:00 CET (noon)",
            timeline="Proposal-based grant; next common deadline Jan 3, 2027, then periodic deadlines",
            skills=["Python", "C", "C++", "Security", "Web", "Research"],
            learning=["security/privacy", "systems/C++", "backend/APIs", "cloud/DevOps"],
            domains=["security/privacy", "developer tools", "databases/infra", "web/full-stack"],
            requirements=[
                "Anyone can apply (individuals, researchers, non-profits, companies) — check specific fund eligibility",
                "Technical project released under an OSI-approved open-source licence",
                "Proposal-based project grant — not an internship or microtask",
                "Next deadline Jan 3, 2027 12:00 CET is very tight",
            ],
            source="curated",
            verified_on=VERIFIED_ON,
        ),
        OssOpportunity(
            id="opensats-grant",
            kind="sponsored_project",
            title="OpenSats grant (rolling)",
            org="OpenSats",
            url="https://opensats.org/apply",
            apply_url="https://opensats.org/apply",
            description=(
                "Rolling grants for free and open-source contributors working on Bitcoin, "
                "nostr and freedom tech. 252 grantees in 40 countries have received funding; "
                "apply any time with a project or ongoing contribution plan."
            ),
            pay_text="Grant funding in BTC; amount varies by project",
            pay_kind="varies",
            pay_usd_est=None,
            pace="project",
            intensity="flexible",
            weekly_hours="Self-paced grant; apply any time",
            remote=True,
            india_eligible="yes",
            student_ok=True,
            experience_required=True,
            availability="open",
            deadline=None,
            deadline_text="Rolling applications — no fixed deadline",
            timeline="Apply any time; review by OpenSats board",
            skills=["C++", "C", "Python", "JavaScript", "Security", "Research"],
            learning=["systems/C++", "security/privacy", "backend/APIs"],
            domains=["security/privacy", "developer tools", "web/full-stack"],
            requirements=[
                "Work must be free and open-source, focused on Bitcoin, nostr or freedom tech",
                "Project/contribution grant — not an internship or microtask",
                "Rolling applications; check current application criteria before applying",
                "Domain is narrower than your ML/data goals — lower fit",
            ],
            source="curated",
            verified_on=VERIFIED_ON,
        ),
        OssOpportunity(
            id="opire-board",
            kind="bounty",
            title="Opire — open-source issue bounties (live board)",
            org="Opire",
            url="https://app.opire.dev/",
            apply_url="https://app.opire.dev/",
            description=(
                "Marketplace where maintainers put cash rewards on GitHub issues. Live open "
                "rewards are fetched from Opire's public API and ranked separately below; use "
                "the board to browse more. Tasks are usually small/days-long."
            ),
            pay_text="Per-issue USD cash rewards (live open rewards fetched when online)",
            pay_kind="varies",
            pay_usd_est=None,
            pace="microtask",
            intensity="flexible",
            weekly_hours="Flexible; tasks typically days or fewer",
            remote=True,
            india_eligible="check",
            student_ok=True,
            experience_required=False,
            availability="open",
            deadline=None,
            deadline_text="Open board — rewards come and go; check live list",
            timeline="Microtasks: claim issue, submit PR, get paid when accepted",
            skills=["Python", "TypeScript", "JavaScript", "Rust", "AI/ML"],
            learning=["backend/APIs", "ML/AI research", "cloud/DevOps"],
            domains=["developer tools", "AI/ML tools", "web/full-stack"],
            requirements=[
                "Find a GitHub issue with a funded reward and acceptance criteria",
                "Check Opire payout support for India and issue status before starting",
                "Payment depends on the reward creator accepting your solution",
                "Never pay any fee to participate in a bounty",
            ],
            source="curated",
            verified_on=VERIFIED_ON,
        ),
    ]
