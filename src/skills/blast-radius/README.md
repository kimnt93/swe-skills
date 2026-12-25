# blast-radius

You get a list of what a change could break elsewhere: in other services, the frontend, messages, tables and settings.
It names the one fact that makes the change safe and proves that fact by running something.

**Use it when:** a change touches what others use, such as shared code, an API answer or a Kafka message. To look for faults in the change itself use `interrogate`.

**Ask for it like this:** "What could break if I rename this field in the orders response?" or "Which services are affected when we change the format of this Kafka message?", or run `/swe:blast-radius`.
