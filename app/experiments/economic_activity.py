"""Optional real labor -> production -> wages cycle for civilization experiments.

The scenario supplies inputs and opportunity rules, not scripted production
outcomes. Work and output are committed through authoritative ACE actions.
"""
from dataclasses import dataclass

from app.domain.models import ActionProposal, WorldState, CharacterState
from app.domain.production import ProductionRecipe, ResourceRequirement
from app.domain.organization import OrganizationRole, OrganizationProductionStatus, Organization
from app.simulation.employment import EmploymentEngine
from app.simulation.economy import EconomicEngine
from app.simulation.organizations import OrganizationEngine, OrganizationError
from app.simulation.engine import SimulationEngine
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.individual_economic_agency import NeedsAwareWorkProvider, WorkOpportunity, WorkChoice
from app.simulation.labor_discipline import LaborDiscipline
from app.domain.labor import EmploymentStatus
from app.simulation.paid_work_commitment import PaidWorkCommitment


@dataclass(frozen=True)
class EnterpriseWorkplace:
    organization_id: str
    manager_id: str
    worker_id: str
    facility_id: str
    contract_id: str
    recipe: ProductionRecipe


def seed_workplaces(store: SQLiteStore, world: WorldState,
                    people: list[CharacterState], organizations: list, *,
                    all_flour: bool = False,
                    flour_batch_output: int = 1,
                    grain_per_flour: int = 2) -> list[EnterpriseWorkplace]:
    """Explicit local hiring and physically costed, scenario-defined recipes.

    The opt-in food fixture changes infrastructure, not work authority or agency.
    """
    if type(all_flour) is not bool or type(flour_batch_output) is not int or not 1 <= flour_batch_output <= 4:
        raise ValueError("Food facility scenario parameters are invalid.")
    if flour_batch_output != 1 and not all_flour:
        raise ValueError("Larger flour batches require explicitly all-flour facilities.")
    if type(grain_per_flour) is not int or grain_per_flour not in (2, 3) or (grain_per_flour != 2 and not all_flour):
        raise ValueError("Nutrient-dense grain recipe requires explicitly costed flour facilities.")
    if len(people) < 2 * len(organizations):
        raise ValueError("Integrated economy requires two residents per enterprise.")
    economy=EconomicEngine(store)
    labor=EmploymentEngine(store,economy)
    organizations_engine=OrganizationEngine(store)
    result=[]
    for index,org in enumerate(organizations):
        manager=people[index]
        # Find an unused local worker, rather than teleporting a distant person.
        eligible=[person for person in people[len(organizations):]
                  if person.body.location_id==manager.body.location_id
                  and person.character_id not in {w.worker_id for w in result}]
        if not eligible:
            raise ValueError("Not enough co-located workers for the experiment scenario.")
        worker=eligible[0]
        with store._connect() as c:
            row=c.execute(
                "SELECT facility_id FROM organization_facilities WHERE organization_id=? AND location_id=? AND active=1",
                (org.organization_id,manager.body.location_id),
            ).fetchone()
            if row is None:
                raise ValueError("Organization lacks initial local facility.")
            facility_id=row["facility_id"]
        economy.create_wallet(world.world_id,worker.character_id,"RUB")
        organizations_engine.add_member(org.organization_id,manager.character_id,
                                         worker.character_id,OrganizationRole.WORKER,
                                         world.simulation_time)
        posting=labor.post_job(world,manager.character_id,org.treasury_account_id,
            "Production worker",3600,"RUB",
            employer_organization_id=org.organization_id,
            workplace_location_id=manager.body.location_id)
        application=labor.apply(world.world_id,worker.character_id,posting.job_id,world.simulation_time)
        contract=labor.decide_application(application.application_id,manager.character_id,True,
                                           world.simulation_time)
        kind="grain" if all_flour or index%2==0 else "ore"
        output="flour" if kind=="grain" else "ingot"
        produced = flour_batch_output if output == "flour" else 1
        recipe=ProductionRecipe(
            recipe_id=(f"scenario-{kind}-batch-{produced}-grain-{grain_per_flour}" if produced != 1 else f"scenario-{kind}"),
            name=f"Process {kind}",
            inputs=[ResourceRequirement(resource_type=kind,quantity=(grain_per_flour if output == "flour" else 2)*produced,unit="units")],
            output_resource_type=output,output_name=output.title(),
            output_quantity=produced,output_unit="units",duration_seconds=100,
            required_facility_type="workshop",
        )
        result.append(EnterpriseWorkplace(
            org.organization_id,manager.character_id,worker.character_id,
            facility_id,contract.contract_id,recipe,
        ))
    return result


def work_opportunities(store: SQLiteStore, world: WorldState,
                       people: list[CharacterState], workplaces: list[EnterpriseWorkplace],
                       *, day: int, individual_work: bool=False,
                       work_provider=None, discipline: LaborDiscipline | None=None,
                       manager_pay=None,
                       paid_work_commitment: PaidWorkCommitment | None=None,
                       livelihood_planner=None, work_audit=None) -> dict[str,int]:
    """Select bounded opportunities from observed local worker and owned inventory.

    This is an explicit, deterministic scenario policy. It cannot force absent
    workers to report, generate input stock, or bypass payroll affordability.
    """
    orgs=OrganizationEngine(store)
    engine=SimulationEngine(store,employment_engine=EmploymentEngine(store,EconomicEngine(store)))
    person_by_id={p.character_id:p for p in people}
    outcomes={"work_accepted":0,"work_skipped":0,"orders_completed":0,
              "voluntary_work_declines":0,
              "work_opportunities_issued":0,
              "work_refusal_physiology":0,"work_refusal_other":0,
              "disciplinary_warnings":0,"disciplinary_dismissals":0,
              "excused_absences":0,
              "manager_absent":0,"worker_absent":0,"insufficient_treasury":0,
              "production_unavailable":0,"work_rejected":0,
              "paid_manager_services":0,"unpaid_manager_services":0,
              "work_choices_reinforced_by_pay":0,"reinforced_work_committed":0,
              "livelihood_work_overrides":0,"livelihood_work_committed":0}
    for job in workplaces:
        if work_audit is not None:
            work_audit.observe(job, person_by_id, world.simulation_time)
        contract=engine.employment_engine.get_contract(job.contract_id)
        if contract is None or contract.status!=EmploymentStatus.ACTIVE:
            outcomes["work_skipped"]+=1
            continue
        worker=person_by_id[job.worker_id]
        manager=person_by_id[job.manager_id]
        with store._connect() as c:
            facility=c.execute("SELECT location_id FROM organization_facilities WHERE facility_id=? AND active=1",
                               (job.facility_id,)).fetchone()
            org=c.execute("SELECT organization_json FROM organizations WHERE organization_id=?",
                          (job.organization_id,)).fetchone()
            treasury=c.execute("SELECT balance_minor FROM economic_accounts WHERE account_id=?",
                               (Organization.model_validate_json(org["organization_json"]).treasury_account_id,)).fetchone()
        reason=None
        if not facility:
            reason="production_unavailable"
        elif worker.body.location_id!=facility["location_id"]:
            reason="worker_absent"
        elif manager.body.location_id!=facility["location_id"]:
            reason="manager_absent"
        elif treasury["balance_minor"]<100:
            reason="insufficient_treasury"
        if reason:
            outcomes[reason]+=1
            outcomes["work_skipped"]+=1
            continue
        # The employer must actually have an executable production shift.
        # An unavailable task cannot trigger an absence sanction.
        order=None
        try:
            order=orgs.start_production(
                job.organization_id,job.manager_id,job.facility_id,job.recipe,
                required_labor_seconds=100,idempotency_key=f"experiment:{day}:{job.organization_id}",
                occurred_at=world.simulation_time,
            )
        except OrganizationError:
            outcomes["production_unavailable"]+=1
            outcomes["work_skipped"]+=1
            continue
        outcomes['work_opportunities_issued']+=1
        reinforced = False
        planned_work = False
        if individual_work:
            with store._connect() as c:
                personal=c.execute("""SELECT balance_minor FROM economic_accounts WHERE
                    world_id=? AND account_type='character' AND owner_id=? AND currency='RUB'""",
                    (world.world_id,worker.character_id)).fetchone()
            req=WorkOpportunity(actor_id=worker.character_id,
                location_id=worker.body.location_id,
                workplace_location_id=facility["location_id"],
                contract_id=job.contract_id,wage_minor=100,
                wallet_minor=int(personal["balance_minor"]) if personal else 0,
                prior_warnings=(sum(status in ("warning","final_warning","dismissed")
                    for _,status in discipline.history(job.contract_id)) if discipline else 0),
                hunger=worker.body.hunger,energy=worker.body.energy,
                initiative=worker.traits.get("initiative",0.5),paid_duration_seconds=100)
            if livelihood_planner is not None:
                baseline = NeedsAwareWorkProvider().decide(req)
                decision = livelihood_planner.decide_work(req, day=day)
                planned_work = decision.action == "work" and baseline.action != "work"
                outcomes["livelihood_work_overrides"] += int(planned_work)
            elif paid_work_commitment is not None:
                decision = paid_work_commitment.decide(req, at=world.simulation_time)
                baseline = paid_work_commitment.baseline.decide(req)
                reinforced = decision.action == "work" and baseline.action == "decline"
                outcomes["work_choices_reinforced_by_pay"] += int(reinforced)
            else:
                decision=WorkChoice.model_validate(
                    (work_provider or NeedsAwareWorkProvider()).decide(req))
            if decision.action!="work":
                # No unearned output, and no standing production reservation.
                orgs.cancel_production(order.order_id,job.manager_id,world.simulation_time)
                outcomes["voluntary_work_declines"]+=1
                if req.energy<0.2 or req.hunger>0.9:
                    outcomes['work_refusal_physiology']+=1
                else:
                    outcomes['work_refusal_other']+=1
                if discipline is not None:
                    attendance=discipline.record_absence(job.contract_id,worker.character_id,
                        day,world.simulation_time)
                    if attendance.status in ("warning","final_warning"):
                        outcomes["disciplinary_warnings"]+=1
                    elif attendance.status=="dismissed":
                        outcomes["disciplinary_dismissals"]+=1
                    elif attendance.status=="excused":
                        outcomes["excused_absences"]+=1
                outcomes["work_skipped"]+=1
                continue
        proposal=ActionProposal(
            world_id=world.world_id,actor_character_id=worker.character_id,
            action_type="work",parameters={
                "contract_id":job.contract_id,"duration_seconds":100,
                "production_order_id":order.order_id,
            },proposed_at=world.simulation_time,
        )
        step=engine.step(world,worker,proposal=proposal,world_characters=people)
        if step.result.accepted:
            outcomes["work_accepted"]+=1
            outcomes["reinforced_work_committed"] += int(reinforced)
            outcomes["livelihood_work_committed"] += int(planned_work)
            if orgs.get_order(order.order_id).status==OrganizationProductionStatus.COMPLETED:
                outcomes["orders_completed"]+=1
                if manager_pay is not None:
                    from app.simulation.economy import EconomicError
                    try:
                        manager_pay.pay_completed_order(order.order_id,job.manager_id,
                            world.simulation_time)
                        outcomes["paid_manager_services"]+=1
                    except EconomicError as exc:
                        if "Insufficient funds" not in str(exc):
                            raise
                        outcomes["unpaid_manager_services"]+=1
        else:
            orgs.cancel_production(order.order_id,job.manager_id,world.simulation_time)
            outcomes["work_rejected"]+=1
            outcomes["work_skipped"]+=1
    return outcomes
