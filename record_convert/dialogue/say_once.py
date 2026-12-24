"""Say Once lines that open a stage-setting reply tree stay until that stage is set.

A Say Once line is spent as soon as it plays, so a player who leaves the talk
during its replies meets the speaker's next greeting on return, and the stage
the replies set is lost (FO3 Stanley's Pip-Boy greeting: stage 23 sits two
choices deep). Such a line instead drops Say Once and asks `GetStageDone ==
0` for every stage its reply tree sets. Its own result script is not counted:
a line that sets its stage as it ends must outlive its own fragment. Only a
player dialogue topic's line qualifies, and only one whose own script is safe
to run again (variables, stages, objectives): a line paying caps, XP or items
stays Say Once.

See: docs/commentary/record_convert_dialogue.md#say-once-reply-trees
"""


#: INFO DATA / ENAM flag Say Once.
SAY_ONCE = 0x04
