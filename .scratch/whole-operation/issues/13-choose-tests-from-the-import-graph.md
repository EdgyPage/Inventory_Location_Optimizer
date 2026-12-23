# Choose tests from the import graph

Type: task
Status: open
Blocked by: 12

## Question

AFK. One command that runs the tests near a change, read off the import graph, and one that runs the
routine suite, following EDA_Helper's `near` and `standard`.

Done when: `near` picks every test file that reaches a changed module, directly or through others; a
deliberate break in a module is caught by `near`; files no import reaches are registered by hand;
and slow files are named in one place. No test is dropped: what a level leaves out is listed.
