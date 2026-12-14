"""The constant specular mask written into a landscape normal map's alpha."""


# Specular mask value written into the new alpha channel.  Oblivion DXT5
# landscape normals average ~77/255; DXT1 sources were authored with no
# specular intent at all, so use a dimmer mask.
SPECULAR_ALPHA = 32
