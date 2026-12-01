"""Fictional sample requests for the fictional company 19-AI-89.

19-AI-89 is an invented managed-IT and office-equipment services provider. Every person,
company, order number, and email address below is made up. Email domains use the reserved
`.example` / `.test` TLDs so nothing can resolve to a real organisation.
"""

from __future__ import annotations

SAMPLE_REQUESTS: list[dict[str, str]] = [
    {
        "id": "REQ-1001",
        "channel": "email",
        "sender_name": "Dana Whitfield",
        "sender_email": "dana.whitfield@mapleridgedental.example",
        "subject": "URGENT - all printers offline at front desk",
        "received_at": "2026-11-30T08:12:00-05:00",
        "body": (
            "Hi 19-AI-89 support,\n\n"
            "Since we opened this morning none of the three printers at our front desk will print. "
            "They show 'offline' on every workstation. We can't print patient intake forms or "
            "receipts and we have a full schedule today.\n\n"
            "Can someone come out or remote in ASAP? I'm at the front desk all day: 555-0142.\n\n"
            "Dana Whitfield\nOffice Manager, Maple Ridge Dental"
        ),
    },
    {
        "id": "REQ-1002",
        "channel": "email",
        "sender_name": "Marcus Oyelaran",
        "sender_email": "m.oyelaran@brightlanelogistics.example",
        "subject": "Quote request: 25 laptops for new hires",
        "received_at": "2026-11-27T14:40:00-05:00",
        "body": (
            "Hello,\n\n"
            "We're hiring a new dispatch team and need 25 laptops imaged with our standard build "
            "before their start date of January 12, 2027. Could you send a quote for mid-range "
            "business laptops with 3-year warranty, plus docking stations?\n\n"
            "Budget approval meeting is December 9, so a quote before then would be ideal.\n\n"
            "Thanks,\nMarcus Oyelaran\nIT Coordinator, Brightlane Logistics"
        ),
    },
    {
        "id": "REQ-1003",
        "channel": "email",
        "sender_name": "Priya Raman",
        "sender_email": "priya.raman@cedarwoodlaw.example",
        "subject": "Change delivery date for order SO-44817",
        "received_at": "2026-11-29T10:05:00-05:00",
        "body": (
            "Hi there,\n\n"
            "Our office will be closed for renovations on December 3rd. Could you move the "
            "delivery for order SO-44817 (2x conference room displays) to Thursday December 10 "
            "instead? Morning delivery preferred.\n\n"
            "Best regards,\nPriya Raman\nOperations, Cedarwood Law Group"
        ),
    },
    {
        "id": "REQ-1004",
        "channel": "email",
        "sender_name": "Tom Becker",
        "sender_email": "accounts@harborviewbakery.example",
        "subject": "Invoice INV-20931 charged twice",
        "received_at": "2026-11-28T09:31:00-05:00",
        "body": (
            "Hello billing team,\n\n"
            "Our card statement shows invoice INV-20931 ($1,240.00) was charged twice on "
            "November 25. Please refund the duplicate charge and confirm by email.\n\n"
            "Tom Becker\nHarborview Bakery - Accounts"
        ),
    },
    {
        "id": "REQ-1005",
        "channel": "web_form",
        "sender_name": "Lena Fischer",
        "sender_email": "lena@northgatestudio.example",
        "subject": "Network install for our new office",
        "received_at": "2026-11-26T16:22:00-05:00",
        "body": (
            "We're moving into a new 2-floor office at 400 Alder Street and need wired + Wi-Fi "
            "network installation (about 30 desks). We'd like the install sometime the week of "
            "December 14. Please tell us which days you have availability.\n\n"
            "Lena Fischer, Northgate Design Studio"
        ),
    },
    {
        "id": "REQ-1006",
        "channel": "email",
        "sender_name": "Robert Hale",
        "sender_email": "rhale@halepropertygroup.example",
        "subject": "Very unhappy with yesterday's service visit",
        "received_at": "2026-11-25T11:47:00-05:00",
        "body": (
            "Your technician was scheduled for 9am yesterday and arrived after noon. He then "
            "left at 2pm saying he needed a part, and the server backup issue is still not fixed. "
            "Nobody has called us since.\n\n"
            "I expect a call from a manager today and a firm date for the fix.\n\n"
            "Robert Hale\nHale Property Group"
        ),
    },
    {
        "id": "REQ-1007",
        "channel": "email",
        "sender_name": None,
        "sender_email": "jt8812@mailbox.test",
        "subject": "re: the thing",
        "received_at": "2026-11-30T07:55:00-05:00",
        "body": (
            "hey can someone call me about the thing we talked about last week? "
            "need it sorted soon. thx"
        ),
    },
    {
        "id": "REQ-1008",
        "channel": "web_form",
        "sender_name": "Aisha Bello",
        "sender_email": "aisha.bello@clearwaterhealth.example",
        "subject": "VPN down for all remote staff",
        "received_at": "2026-11-30T09:03:00-05:00",
        "body": (
            "Since about 8am none of our 14 remote staff can connect to the VPN. Error says "
            "'authentication server not responding'. Office staff are fine. This is blocking "
            "our billing team from working.\n\n"
            "Aisha Bello, Practice Administrator, Clearwater Health Partners"
        ),
    },
    {
        "id": "REQ-1009",
        "channel": "email",
        "sender_name": "Kevin Tran",
        "sender_email": "kevin.tran@summitcpa.example",
        "subject": "Remove 2 monitors from our order",
        "received_at": "2026-11-27T13:15:00-05:00",
        "body": (
            "Hi,\n\nPlease remove two of the 27\" monitors from our pending order. We only need "
            "four now instead of six. Everything else stays the same.\n\nKevin\nSummit CPA"
        ),
    },
    {
        "id": "REQ-1010",
        "channel": "web_form",
        "sender_name": "Grace Liu",
        "sender_email": "grace.liu@lotuscafe.example",
        "subject": "Do you recycle old computers?",
        "received_at": "2026-11-24T15:02:00-05:00",
        "body": (
            "Hello! We have about 10 old desktop computers and a couple of printers in storage. "
            "Do you offer recycling or secure disposal, and is there a cost? No rush.\n\n"
            "Grace, Lotus Cafe"
        ),
    },
    {
        "id": "REQ-1011",
        "channel": "email",
        "sender_name": "Samuel Okafor",
        "sender_email": "sokafor@riverbendschools.example",
        "subject": "Managed services contract renewal",
        "received_at": "2026-11-26T10:40:00-05:00",
        "body": (
            "Good morning,\n\n"
            "Our managed IT services agreement expires December 31, 2026. Before our board "
            "meeting on December 16 we need renewal pricing for the same scope, and an option "
            "that adds after-hours support.\n\n"
            "Samuel Okafor\nDirector of Technology, Riverbend Charter Schools"
        ),
    },
    {
        "id": "REQ-1012",
        "channel": "email",
        "sender_name": "Hector Alvarez",
        "sender_email": "h.alvarez@alvarezmfg.example",
        "subject": "Server room AC failed - temperature rising",
        "received_at": "2026-11-30T06:48:00-05:00",
        "body": (
            "Our server room air conditioning unit failed overnight. Room is at 34C and climbing. "
            "The servers you manage for us are throwing temperature warnings. Should we shut them "
            "down? Please advise immediately. Mobile 555-0199.\n\n"
            "Hector Alvarez, Plant Manager, Alvarez Manufacturing"
        ),
    },
    {
        "id": "REQ-1013",
        "channel": "email",
        "sender_name": "Nora Svensson",
        "sender_email": "vendors@pinecrestuniversity.example",
        "subject": "Vendor onboarding - tax form needed",
        "received_at": "2026-11-25T09:10:00-05:00",
        "body": (
            "Hello,\n\nTo set 19-AI-89 up as an approved vendor we need a completed W-9 form and "
            "a certificate of insurance. Please send both by December 11.\n\n"
            "Nora Svensson\nProcurement, Pinecrest University"
        ),
    },
    {
        "id": "REQ-1014",
        "channel": "web_form",
        "sender_name": "Olivia Grant",
        "sender_email": "ogrant@grantarchitects.example",
        "subject": "3 new starters on Monday Dec 7",
        "received_at": "2026-11-30T11:20:00-05:00",
        "body": (
            "We have three new employees starting Monday December 7. They each need an email "
            "account, a laptop from our spare stock set up, and access to the shared project "
            "drive. Names to follow.\n\nOlivia Grant, Grant & Rowe Architects"
        ),
    },
    {
        "id": "REQ-1015",
        "channel": "email",
        "sender_name": "Front Desk",
        "sender_email": "frontdesk@sharedmail.test",
        "subject": "FW: FW: computer issue",
        "received_at": "2026-11-29T17:45:00-05:00",
        "body": (
            "---------- Forwarded message ----------\n"
            "> can you forward this to the IT company\n"
            "> ---------- Forwarded message ----------\n"
            "> > the computer in room 2 keeps restarting by itself, started tuesday\n\n"
            "(sent from the front desk shared inbox)"
        ),
    },
    {
        "id": "REQ-1016",
        "channel": "email",
        "sender_name": "Tom Becker",
        "sender_email": "accounts@harborviewbakery.example",
        "subject": "RE: Invoice INV-20931 charged twice - still no reply",
        "received_at": "2026-11-30T12:05:00-05:00",
        "body": (
            "This is my second email about the duplicate charge on INV-20931. We are a small "
            "business and $1,240 matters. If I don't hear back by Wednesday December 2 I will "
            "dispute it with our bank.\n\nTom Becker\nHarborview Bakery"
        ),
    },
    {
        "id": "REQ-1017",
        "channel": "email",
        "sender_name": "Elaine Morrow",
        "sender_email": "emorrow@morrowlegal.example",
        "subject": "Laptop drive failed - need files recovered by Friday",
        "received_at": "2026-11-30T10:30:00-05:00",
        "body": (
            "My laptop won't boot and makes a clicking noise. It has case documents I need for a "
            "filing due this Friday, December 4. Is data recovery possible and how quickly? "
            "I can drop it off today.\n\nElaine Morrow, Morrow Legal Services"
        ),
    },
    {
        "id": "REQ-1018",
        "channel": "web_form",
        "sender_name": "Jonas Weber",
        "sender_email": "partners@kestrelsystems.example",
        "subject": "Reseller partnership inquiry",
        "received_at": "2026-11-24T12:00:00-05:00",
        "body": (
            "Hi, Kestrel Systems distributes rugged tablets for field teams. We're looking for "
            "regional service partners and would like to explore a reseller arrangement with "
            "19-AI-89. Open to a call in January.\n\nJonas Weber, Partnerships, Kestrel Systems"
        ),
    },
]
