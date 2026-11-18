#version 330 core

layout (location = 0) in vec3 aPos;
layout (location = 1) in float aAlphaRatio;

uniform mat4 uProjection;
uniform mat4 uView;
uniform mat4 uModel;
uniform float uTime;
uniform float uState;

out float vAlpha;

void main() {
    float rotAngle = uTime * ((uState == 1.0) ? 1.5 : 0.6);
    mat3 rotY = mat3(
        cos(rotAngle), 0.0, sin(rotAngle),
        0.0,           1.0, 0.0,
        -sin(rotAngle),0.0, cos(rotAngle)
    );
    vec3 animatedPos = rotY * aPos;

    gl_Position = uProjection * uView * uModel * vec4(animatedPos, 1.0);
    vAlpha = aAlphaRatio;
}
