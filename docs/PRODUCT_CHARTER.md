# Product Charter — Artificial Civilization Engine

**Document status:** Foundational draft  
**Version:** 0.1

## 1. Purpose

Artificial Civilization Engine (ACE) is a platform for experimenting with persistent artificial individuals and societies in a shared simulated world.

The long-term goal is not to generate a convincing scene or a sequence of entertaining conversations. It is to build a system in which inhabitants maintain continuity over time, act on their own internal state and limited knowledge, interact with one another and their environment, and collectively produce developments that were not explicitly authored by the developer.

## 2. The central proposition

The developer establishes:

- the initial world and its starting conditions;
- physical, biological, and resource constraints;
- the mechanisms through which inhabitants perceive, act, learn, and interact;
- the technical boundaries and safety controls of the simulation.

The developer does not predefine:

- each inhabitant's life path;
- their final personality, beliefs, values, or interests;
- which inhabitants become leaders, criminals, researchers, workers, or other social actors;
- the institutions, culture, political arrangements, or history that must emerge;
- a predetermined ending or ideal form of society.

The system supplies mechanisms and constraints. The inhabitants' histories are produced through interaction between those mechanisms, their individual states, and events in the world.

## 3. Foundational principles

### 3.1 Persistence

The world and its inhabitants must have state that survives simulation steps, pauses, process restarts, and restoration from saved data.

### 3.2 Individuality and continuity

An inhabitant is not a stateless prompt. Their decisions must be conditioned by their own history, memories, beliefs, goals, relationships, body, and current circumstances.

### 3.3 Epistemic boundaries

The simulation must distinguish:
- directly experienced information;
- information observed but not fully understood;
- information received from another inhabitant;
- conclusions and hypotheses;
- false, uncertain, outdated, or forgotten information.

No inhabitant should automatically receive the developer's global view of the world.

### 3.4 Emergence without guaranteed outcomes

The system should make social structures possible without requiring that any particular structure appears. Emergence must not be confused with randomness: important developments should have traceable causes.

### 3.5 Causal world model

The world state is authoritative. A language model may propose interpretations or actions, but it must not silently rewrite authoritative facts or bypass world rules.

### 3.6 Replaceable cognition providers

ACE must not depend architecturally on one LLM vendor or model. Model access is mediated through an internal provider interface. Core simulation rules must remain executable without an LLM.

### 3.7 Observability without authorship

The developer needs tools to inspect population-level patterns, individual histories, relationships, and events. Inspection must be distinct from intervention. Administrative interventions should be explicit and logged.

## 4. Intended scope of the long-term system

The long-term research direction may include:

- spatial environments, objects, resources, and physical constraints;
- biological bodies, health, development, reproduction, aging, and death;
- perception, cognition, memory, emotion, needs, goals, and personality development;
- interpersonal relationships, families, groups, organizations, and institutions;
- labor, production, ownership, trade, markets, and economic dependencies;
- law, politics, culture, education, science, religion, conflict, and technological change;
- multiple settlements, regions, and states;
- observation, experiment management, save/restore, branching, and analysis.

These are long-term domains, not requirements for the first prototype.

## 5. Initial experimental strategy

Start with a deliberately constrained environment and a very small population. The first experiment should test several properties together:

1. an inhabitant has persistent internal state;
2. the inhabitant receives only information available to them;
3. events can affect memory, beliefs, goals, and decisions;
4. decisions are validated against the actual world state;
5. actions produce explicit state transitions and recorded events;
6. the simulation can be saved, restarted, and restored without losing identity or history.

Only after this loop is reliable should the project add more inhabitants and social complexity.

## 6. Non-goals for the first prototype

- A realistic planet or complete modern Earth.
- Ten thousand inhabitants or multiple states.
- Full biological or neurological simulation.
- A complete economy or industrial supply chain.
- Real-world autonomous accounts, purchases, payments, or publishing.
- A graphical 3D world.
- Training a proprietary foundation model.
- Claims about consciousness or subjective experience.

## 7. Realism and feasibility

“Maximum realism” is a direction, not a promise to simulate every physical detail. ACE should use layered fidelity: model a mechanism in enough detail to preserve the causal relationships relevant to the experiment.

For example, an enterprise may initially be represented through workforce, inputs, production capacity, output, costs, obligations, and demand. It does not need a simulation of every machine component unless an experiment requires that detail.

The same principle applies to biology and psychology. Models should be explicit about their assumptions and limitations. A label assigned to a simulated condition does not make it medically or scientifically valid.

## 8. Safety boundary

The initial system is a closed simulation. Simulated inhabitants must not independently operate real accounts, spend money, publish content, contact people, or control external systems.

Any future bridge to external tools must be isolated behind a permission and validation gateway, with explicit allowlists, limits, logs, and a reliable emergency stop. Simulation actions and real-world actions are separate domains.

## 9. Success criteria

The first prototype is successful if it demonstrates, with tests and inspectable traces:

- identity and state continuity across save/restore;
- individual memories with source and confidence distinctions;
- bounded knowledge;
- decisions conditioned on individual state and available information;
- validated actions and causal world updates;
- reproducible event logs for debugging;
- replaceable or optional LLM integration;
- meaningful variation between runs without hiding the causes of outcomes.

A compelling transcript alone is not sufficient evidence.
